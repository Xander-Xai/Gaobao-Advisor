package com.xsuperplay.gaobao.catalog;

import tools.jackson.core.JacksonException;
import tools.jackson.core.type.TypeReference;
import tools.jackson.databind.ObjectMapper;
import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.security.NoSuchAlgorithmException;
import java.util.ArrayList;
import java.util.LinkedHashSet;
import java.util.List;
import java.util.Set;
import java.util.UUID;
import org.springframework.dao.DuplicateKeyException;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Isolation;
import org.springframework.transaction.annotation.Transactional;

/**
 * Application layer for the admissions-import governance loop.
 *
 * All mutations run on the dedicated write transaction manager. Health of the
 * loop relies on three guarantees implemented here:
 * <ul>
 *   <li>idempotent create keyed by {@code (idempotency_key, request_hash)};</li>
 *   <li>server-authoritative state machine with optimistic version checks;</li>
 *   <li>a single publish transaction that either exposes every row or none.</li>
 * </ul>
 */
@Service
public class AdmissionImportService {
    static final int MAX_RECORDS = 1000;
    static final int MAX_IDEMPOTENCY_KEY = 128;
    static final String RESOURCE_TYPE = "admission_import_batch";
    private static final TypeReference<List<ImportIssue>> ISSUE_LIST = new TypeReference<>() {};

    private final AdmissionImportWriteRepository repository;
    private final AdmissionValidationEngine engine;
    private final ObjectMapper objectMapper;

    public AdmissionImportService(
            AdmissionImportWriteRepository repository,
            AdmissionValidationEngine engine,
            ObjectMapper objectMapper) {
        this.repository = repository;
        this.engine = engine;
        this.objectMapper = objectMapper;
    }

    @Transactional(
            transactionManager = "writeTransactionManager",
            isolation = Isolation.READ_COMMITTED,
            rollbackFor = Exception.class)
    public ImportBatchDetail create(
            CreateImportBatchRequest request, String idempotencyKey, AdminPrincipal principal, String requestId) {
        requireCreateRequest(request, idempotencyKey);
        String key = idempotencyKey.trim();
        String hash = requestHash(request);

        var existing = repository.findRequest(key);
        if (existing.isPresent()) {
            return replay(existing.get(), hash);
        }

        long requestRowId;
        try {
            requestRowId = repository.insertRequest(key, hash, principal.actor());
        } catch (DuplicateKeyException race) {
            // Another request with the same key committed between our read and
            // insert. The unique constraint is the arbiter.
            var raced = repository.findRequest(key);
            if (raced.isPresent()) {
                return replay(raced.get(), hash);
            }
            throw race;
        }

        long batchId = repository.insertBatch(
                trimToNull(request.title(), 200), trimToNull(request.sourceNote(), 500),
                AdmissionImportState.DRAFT.name(), principal.actor());
        int rowNo = 1;
        for (ImportRecordInput record : request.records()) {
            repository.insertRecord(batchId, rowNo++, record);
        }
        repository.bindRequest(requestRowId, batchId);
        audit(requestId, principal, "admission_import.create", batchId, "SUCCESS",
                "{\"records\":" + request.records().size() + "}");
        return detail(batchId);
    }

    @Transactional(
            transactionManager = "writeTransactionManager",
            isolation = Isolation.READ_COMMITTED,
            rollbackFor = Exception.class)
    public ImportBatchDetail validate(long batchId, AdminPrincipal principal, String requestId) {
        AdmissionImportWriteRepository.BatchRow batch = requireBatch(batchId);
        AdmissionImportState from = AdmissionImportState.parse(batch.state());
        if (from != AdmissionImportState.DRAFT && from != AdmissionImportState.VALIDATION_FAILED) {
            throw CatalogException.conflict(
                    "INVALID_TRANSITION", "Only DRAFT or VALIDATION_FAILED batches can be validated");
        }
        int marked = repository.markValidating(batchId, from.name(), batch.version());
        if (marked != 1) {
            throw conflict();
        }

        List<AdmissionImportWriteRepository.StagedRow> staged = repository.findRecords(batchId);
        List<ImportRecordInput> inputs = new ArrayList<>(staged.size());
        Set<Long> schoolIds = new LinkedHashSet<>();
        Set<Long> majorIds = new LinkedHashSet<>();
        for (AdmissionImportWriteRepository.StagedRow row : staged) {
            inputs.add(toInput(row));
            if (row.schoolId() != null && row.schoolId() > 0) {
                schoolIds.add(row.schoolId());
            }
            if (row.majorId() != null && row.majorId() > 0) {
                majorIds.add(row.majorId());
            }
        }

        AdmissionValidationEngine.ValidationResult result = engine.validate(
                inputs, repository.existingSchoolIds(schoolIds), repository.existingMajorIds(majorIds));
        for (int i = 0; i < staged.size(); i++) {
            AdmissionValidationEngine.ValidatedRecord validated = result.records().get(i);
            repository.updateRecordValidation(
                    staged.get(i).id(), validated.status(), writeIssues(validated.issues()));
        }

        String finalState = result.invalidCount() == 0
                ? AdmissionImportState.VALIDATED.name()
                : AdmissionImportState.VALIDATION_FAILED.name();
        int finished = repository.finishValidation(
                batchId, batch.version() + 1, finalState, staged.size(),
                result.validCount(), result.invalidCount(), principal.actor());
        if (finished != 1) {
            throw conflict();
        }
        audit(requestId, principal, "admission_import.validate", batchId,
                result.invalidCount() == 0 ? "VALIDATED" : "VALIDATION_FAIL",
                "{\"valid\":" + result.validCount() + ",\"invalid\":" + result.invalidCount() + "}");
        return detail(batchId);
    }

    @Transactional(transactionManager = "writeTransactionManager", rollbackFor = Exception.class)
    public ImportBatchDetail approve(long batchId, AdminPrincipal principal, String requestId) {
        AdmissionImportWriteRepository.BatchRow batch = requireBatch(batchId);
        AdmissionImportState from = AdmissionImportState.parse(batch.state());
        if (from != AdmissionImportState.VALIDATED) {
            throw CatalogException.conflict("INVALID_TRANSITION", "Only VALIDATED batches can be approved");
        }
        int updated = repository.approve(batchId, from.name(), batch.version(), principal.actor());
        if (updated != 1) {
            throw conflict();
        }
        audit(requestId, principal, "admission_import.approve", batchId, "APPROVED", null);
        return detail(batchId);
    }

    @Transactional(transactionManager = "writeTransactionManager", rollbackFor = Exception.class)
    public ImportBatchDetail reject(long batchId, String reason, AdminPrincipal principal, String requestId) {
        AdmissionImportWriteRepository.BatchRow batch = requireBatch(batchId);
        AdmissionImportState from = AdmissionImportState.parse(batch.state());
        if (from != AdmissionImportState.VALIDATED) {
            throw CatalogException.conflict("INVALID_TRANSITION", "Only VALIDATED batches can be rejected");
        }
        String note = trimToNull(reason, 500);
        int updated = repository.reject(batchId, from.name(), batch.version(), principal.actor(), note);
        if (updated != 1) {
            throw conflict();
        }
        audit(requestId, principal, "admission_import.reject", batchId, "REJECTED", null);
        return detail(batchId);
    }

    @Transactional(
            transactionManager = "writeTransactionManager",
            isolation = Isolation.READ_COMMITTED,
            rollbackFor = Exception.class)
    public PublishOutcome publish(long batchId, AdminPrincipal principal, String requestId) {
        AdmissionImportWriteRepository.BatchRow batch = requireBatch(batchId);
        AdmissionImportState from = AdmissionImportState.parse(batch.state());
        if (from != AdmissionImportState.APPROVED) {
            throw CatalogException.conflict(
                    "INVALID_TRANSITION", "Only APPROVED batches can be published (was " + from + ")");
        }
        // Claim the batch first. If anything below fails this update rolls back
        // with the rest of the transaction, leaving the batch APPROVED.
        int claimed = repository.markPublished(batchId, from.name(), batch.version(), principal.actor());
        if (claimed != 1) {
            throw conflict();
        }

        List<AdmissionImportWriteRepository.StagedRow> records = repository.findRecords(batchId);
        int inserted = 0;
        int updated = 0;
        for (AdmissionImportWriteRepository.StagedRow row : records) {
            if (!"VALID".equals(row.validationStatus())) {
                throw CatalogException.conflict(
                        "INVALID_STATE", "Batch contains non-valid staged rows; refuse to publish");
            }
            int affected = repository.upsertAdmissionScore(row);
            if (affected == 1) {
                inserted++;
            } else {
                updated++;
            }
        }
        repository.insertPublishLog(
                batchId, principal.actor(), records.size(), inserted, updated,
                "{\"inserted\":" + inserted + ",\"updated\":" + updated + "}");
        audit(requestId, principal, "admission_import.publish", batchId, "PUBLISHED",
                "{\"records\":" + records.size() + ",\"inserted\":" + inserted + ",\"updated\":" + updated + "}");
        return new PublishOutcome(batchId, AdmissionImportState.PUBLISHED.name(), records.size(), inserted, updated);
    }

    public List<ImportBatchView> list(int limit) {
        int bounded = Math.max(1, Math.min(limit, 200));
        return repository.listBatches(bounded).stream().map(AdmissionImportService::toView).toList();
    }

    public ImportBatchDetail get(long batchId) {
        requireBatch(batchId);
        return detail(batchId);
    }

    // ------------------------------------------------------------------ helpers

    private ImportBatchDetail detail(long batchId) {
        AdmissionImportWriteRepository.BatchRow batch = requireBatch(batchId);
        List<ImportRecordView> records = repository.findRecords(batchId).stream()
                .map(this::toViewWithIssues)
                .toList();
        return new ImportBatchDetail(toView(batch), records);
    }

    private ImportBatchDetail replay(AdmissionImportWriteRepository.RequestRow existing, String hash) {
        if (!existing.requestHash().equals(hash)) {
            throw CatalogException.conflict(
                    "IDEMPOTENCY_CONFLICT", "Idempotency-Key was reused with a different request body");
        }
        if (existing.batchId() == null) {
            throw CatalogException.conflict(
                    "IDEMPOTENCY_IN_PROGRESS", "Original request has not finished committing");
        }
        return detail(existing.batchId());
    }

    private AdmissionImportWriteRepository.BatchRow requireBatch(long batchId) {
        return repository.findBatch(batchId).orElseThrow(
                () -> CatalogException.notFound("BATCH_NOT_FOUND", "Import batch " + batchId + " was not found"));
    }

    private static CatalogException conflict() {
        return CatalogException.conflict(
                "CONCURRENT_MODIFICATION", "Import batch changed concurrently; reload and retry");
    }

    private void audit(
            String requestId, AdminPrincipal principal, String action, long batchId, String outcome, String detail) {
        repository.insertAudit(
                requestId == null || requestId.isBlank() ? UUID.randomUUID().toString() : requestId,
                principal.actor(), principal.role(), action, RESOURCE_TYPE,
                Long.toString(batchId), outcome, detail);
    }

    private static void requireCreateRequest(CreateImportBatchRequest request, String idempotencyKey) {
        if (idempotencyKey == null || idempotencyKey.isBlank()) {
            throw CatalogException.badRequest("IDEMPOTENCY_KEY_REQUIRED", "Idempotency-Key header is required");
        }
        if (idempotencyKey.trim().length() > MAX_IDEMPOTENCY_KEY) {
            throw CatalogException.badRequest("INVALID_IDEMPOTENCY_KEY", "Idempotency-Key is too long");
        }
        if (request == null || request.records() == null || request.records().isEmpty()) {
            throw CatalogException.badRequest("EMPTY_IMPORT", "At least one record is required");
        }
        if (request.records().size() > MAX_RECORDS) {
            throw CatalogException.badRequest("IMPORT_TOO_LARGE", "At most " + MAX_RECORDS + " records per batch");
        }
    }

    private String requestHash(CreateImportBatchRequest request) {
        try {
            byte[] canonical = objectMapper.writeValueAsBytes(request);
            byte[] digest = MessageDigest.getInstance("SHA-256").digest(canonical);
            StringBuilder builder = new StringBuilder(digest.length * 2);
            for (byte b : digest) {
                builder.append(String.format("%02x", b));
            }
            return builder.toString();
        } catch (JacksonException exc) {
            throw CatalogException.badRequest("INVALID_REQUEST_BODY", "Request body cannot be hashed");
        } catch (NoSuchAlgorithmException exc) {
            throw new IllegalStateException("SHA-256 unavailable", exc);
        }
    }

    private String writeIssues(List<ImportIssue> issues) {
        if (issues == null || issues.isEmpty()) {
            return null;
        }
        try {
            return objectMapper.writeValueAsString(issues);
        } catch (JacksonException exc) {
            throw new IllegalStateException("Could not serialize validation issues", exc);
        }
    }

    private List<ImportIssue> readIssues(String json) {
        if (json == null || json.isBlank()) {
            return List.of();
        }
        try {
            return objectMapper.readValue(json, ISSUE_LIST);
        } catch (JacksonException exc) {
            return List.of();
        }
    }

    private static ImportRecordInput toInput(AdmissionImportWriteRepository.StagedRow row) {
        return new ImportRecordInput(
                row.schoolId(), row.majorId(), row.province(), row.year(), row.batch(), row.subjectType(),
                row.minScore(), row.avgScore(), row.maxScore(), row.minRank(), row.planCount(),
                row.standardizedBatch());
    }

    private static ImportRecordView toView(AdmissionImportWriteRepository.StagedRow row) {
        return new ImportRecordView(
                row.id(), row.rowNo(), row.schoolId(), row.majorId(), row.province(), row.year(), row.batch(),
                row.standardizedBatch(), row.subjectType(), row.minScore(), row.avgScore(), row.maxScore(),
                row.minRank(), row.planCount(), row.validationStatus(), List.of());
    }

    private ImportRecordView toViewWithIssues(AdmissionImportWriteRepository.StagedRow row) {
        return new ImportRecordView(
                row.id(), row.rowNo(), row.schoolId(), row.majorId(), row.province(), row.year(), row.batch(),
                row.standardizedBatch(), row.subjectType(), row.minScore(), row.avgScore(), row.maxScore(),
                row.minRank(), row.planCount(), row.validationStatus(), readIssues(row.issuesJson()));
    }

    private static ImportBatchView toView(AdmissionImportWriteRepository.BatchRow row) {
        return new ImportBatchView(
                row.id(), row.title(), row.sourceNote(), row.state(), row.version(), row.recordCount(),
                row.validCount(), row.invalidCount(), row.createdBy(), row.validatedBy(), row.approvedBy(),
                row.publishedBy(), row.rejectReason(), row.createdAt(), row.updatedAt(), row.validatedAt(),
                row.approvedAt(), row.publishedAt());
    }

    private static String trimToNull(String value, int max) {
        if (value == null) {
            return null;
        }
        String trimmed = value.trim();
        if (trimmed.isEmpty()) {
            return null;
        }
        if (trimmed.length() > max) {
            throw CatalogException.badRequest("FIELD_TOO_LONG", "Field exceeds " + max + " characters");
        }
        return trimmed;
    }
}
