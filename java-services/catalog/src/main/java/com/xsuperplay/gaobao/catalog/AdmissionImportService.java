package com.xsuperplay.gaobao.catalog;

import tools.jackson.core.JacksonException;
import tools.jackson.core.type.TypeReference;
import tools.jackson.databind.ObjectMapper;
import java.security.MessageDigest;
import java.security.NoSuchAlgorithmException;
import java.util.ArrayList;
import java.util.LinkedHashSet;
import java.util.List;
import java.util.Map;
import java.util.Set;
import java.util.TreeMap;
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
 *   <li>idempotent create keyed by {@code (actor, idempotency_key, request_hash)};</li>
 *   <li>server-authoritative state machine with optimistic version checks;</li>
 *   <li>a single publish transaction that either exposes every row or none.</li>
 * </ul>
 */
@Service
public class AdmissionImportService {
    static final int MAX_RECORDS = 1000;
    static final int MAX_IDEMPOTENCY_KEY = 128;
    static final int MAX_REQUEST_ID = 64;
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

        var existing = repository.findRequest(key, principal.actor());
        if (existing.isPresent()) {
            return replay(existing.get(), hash);
        }

        List<ImportRecordInput> records = new ArrayList<>(request.records().size());
        for (ImportRecordInput record : request.records()) {
            records.add(AdmissionValidationEngine.normalizeRecord(record));
        }
        List<ImportIssue> stagingIssues = preValidateRecords(records);
        if (!stagingIssues.isEmpty()) {
            throw CatalogException.badRequest("INVALID_IMPORT_RECORD", stagingIssues.get(0).message());
        }

        long requestRowId;
        try {
            requestRowId = repository.insertRequest(key, hash, principal.actor());
        } catch (DuplicateKeyException race) {
            // Another request with the same key committed between our read and
            // insert. The unique constraint is the arbiter.
            var raced = repository.findRequest(key, principal.actor());
            if (raced.isPresent()) {
                return replay(raced.get(), hash);
            }
            // The key is held by a different actor. The current DB constraint is
            // UNIQUE(idempotency_key) only; a later migration should scope it to
            // (idempotency_key, actor). Until then refuse without disclosing the
            // other actor's batch.
            throw CatalogException.conflict(
                    "IDEMPOTENCY_KEY_IN_USE", "Idempotency-Key is already in use by another actor");
        }

        long batchId = repository.insertBatch(
                trimToNull(request.title(), 200), trimToNull(request.sourceNote(), 500),
                AdmissionImportState.DRAFT.name(), principal.actor());
        int rowNo = 1;
        for (ImportRecordInput record : records) {
            repository.insertRecord(batchId, rowNo++, record);
        }
        repository.bindRequest(requestRowId, batchId);
        audit(requestId, principal, "admission_import.create", batchId, "SUCCESS",
                "{\"records\":" + records.size() + "}");
        return detail(batchId);
    }

    @Transactional(
            transactionManager = "writeTransactionManager",
            isolation = Isolation.READ_COMMITTED,
            rollbackFor = Exception.class)
    public ImportBatchDetail validate(long batchId, AdminPrincipal principal, String requestId) {
        AdmissionImportWriteRepository.BatchRow batch = requireBatch(batchId);
        AdmissionImportState from = AdmissionImportState.parse(batch.state());
        AdmissionImportState.assertTransition(from, AdmissionImportState.VALIDATING);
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
        AdmissionImportState.assertTransition(from, AdmissionImportState.APPROVED);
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
        AdmissionImportState.assertTransition(from, AdmissionImportState.REJECTED);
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
        if (from == AdmissionImportState.PUBLISHED) {
            // A client that retries the *same* publish (same X-Request-Id) after a
            // lost response gets a read-only replay of the committed outcome. A
            // different/new request still gets 409, so concurrent duplicates keep
            // the documented one-winner/one-409 contract and never re-upsert.
            String retryRequestId = validatedRequestId(requestId);
            String originalRequestId = repository.findPublishAuditRequestId(batchId).orElse(null);
            if (retryRequestId == null || !retryRequestId.equals(originalRequestId)) {
                throw CatalogException.conflict(
                        "PUBLISH_ALREADY_COMMITTED",
                        "Batch is already published; retry with the original X-Request-Id to replay");
            }
            AdmissionImportWriteRepository.PublishLogRow published = repository.findPublishLog(batchId)
                    .orElseThrow(() -> CatalogException.conflict(
                            "PUBLISH_LOG_MISSING", "Published batch is missing its publish log"));
            return new PublishOutcome(
                    batchId,
                    AdmissionImportState.PUBLISHED.name(),
                    published.recordCount(),
                    published.insertedCount(),
                    published.updatedCount());
        }
        AdmissionImportState.assertTransition(from, AdmissionImportState.PUBLISHED);

        List<AdmissionImportWriteRepository.StagedRow> records = repository.findRecords(batchId);
        requirePublishable(batch, records);
        requirePublishableData(records);

        // Claim the batch after the data is known-good. If anything below fails
        // this update rolls back with the rest of the transaction, leaving the
        // batch APPROVED.
        int claimed = repository.markPublished(batchId, from.name(), batch.version(), principal.actor());
        if (claimed != 1) {
            throw conflict();
        }

        int inserted = 0;
        int updated = 0;
        for (AdmissionImportWriteRepository.StagedRow row : records) {
            // The repository arbitrates insert-vs-update through the database
            // unique key (atomic INSERT, then duplicate-key UPDATE). This is
            // race-safe and independent of the driver-dependent affected-row
            // count, so two concurrent publishers of the same new business key
            // report one honest insert and one honest update.
            if (repository.upsertAdmissionScore(row) == AdmissionImportWriteRepository.UPSERT_INSERTED) {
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
        String safeRequestId = validatedRequestId(requestId);
        if (safeRequestId == null) {
            safeRequestId = UUID.randomUUID().toString();
        }
        repository.insertAudit(
                safeRequestId,
                principal.actor(), principal.role(), action, RESOURCE_TYPE,
                Long.toString(batchId), outcome, detail);
    }

    private static String validatedRequestId(String requestId) {
        if (requestId == null || requestId.isBlank()) {
            return null;
        }
        String trimmed = requestId.trim();
        if (trimmed.length() > MAX_REQUEST_ID) {
            throw CatalogException.badRequest(
                    "INVALID_REQUEST_ID", "X-Request-Id must be at most " + MAX_REQUEST_ID + " characters");
        }
        return trimmed;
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

    String requestHash(CreateImportBatchRequest request) {
        try {
            // Canonical form: normalized title/source, sorted keys, and rows
            // sorted by their canonical representation so whitespace or record
            // order cannot create false idempotency conflicts.
            Map<String, Object> canonical = new TreeMap<>();
            canonical.put("title", AdmissionValidationEngine.normalize(request.title()));
            canonical.put("source_note", AdmissionValidationEngine.normalize(request.sourceNote()));
            List<String> rows = new ArrayList<>();
            if (request.records() != null) {
                for (ImportRecordInput record : request.records()) {
                    rows.add(canonicalRecord(record));
                }
            }
            rows.sort(String::compareTo);
            canonical.put("records", rows);
            byte[] serialized = objectMapper.writeValueAsBytes(canonical);
            byte[] digest = MessageDigest.getInstance("SHA-256").digest(serialized);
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

    private String canonicalRecord(ImportRecordInput record) throws JacksonException {
        if (record == null) {
            return "null";
        }
        ImportRecordInput normalized = AdmissionValidationEngine.normalizeRecord(record);
        Map<String, Object> row = new TreeMap<>();
        row.put("school_id", normalized.schoolId());
        row.put("major_id", normalized.majorId());
        row.put("province", normalized.province());
        row.put("year", normalized.year());
        row.put("batch", normalized.batch());
        row.put("subject_type", normalized.subjectType());
        row.put("min_score", normalized.minScore());
        row.put("avg_score", normalized.avgScore());
        row.put("max_score", normalized.maxScore());
        row.put("min_rank", normalized.minRank());
        row.put("plan_count", normalized.planCount());
        row.put("standardized_batch", normalized.standardizedBatch());
        return objectMapper.writeValueAsString(row);
    }

    /**
     * Pure syntactic pre-check run before any staging write so malformed rows
     * surface as a 400 validation error instead of a NOT NULL or truncation 500.
     */
    static List<ImportIssue> preValidateRecords(List<ImportRecordInput> records) {
        List<ImportIssue> issues = new ArrayList<>();
        for (int i = 0; i < records.size(); i++) {
            int rowNo = i + 1;
            ImportRecordInput record = records.get(i);
            if (record == null) {
                issues.add(ImportIssue.error("EMPTY_RECORD", "record", "row " + rowNo + ": record is empty"));
                continue;
            }
            if (record.schoolId() == null || record.schoolId() <= 0) {
                issues.add(ImportIssue.error(
                        "SCHOOL_REQUIRED", "school_id", "row " + rowNo + ": school_id is required and positive"));
            }
            checkStagingLength(record.province(), 20, "province", "PROVINCE_TOO_LONG", rowNo, issues);
            checkStagingLength(record.batch(), 20, "batch", "BATCH_TOO_LONG", rowNo, issues);
            checkStagingLength(
                    record.standardizedBatch(), 20, "standardized_batch",
                    "STANDARDIZED_BATCH_TOO_LONG", rowNo, issues);
            checkStagingLength(record.subjectType(), 10, "subject_type", "SUBJECT_TOO_LONG", rowNo, issues);
        }
        return issues;
    }

    private static void checkStagingLength(
            String value, int max, String field, String code, int rowNo, List<ImportIssue> issues) {
        if (value == null) {
            return;
        }
        if (value.length() > max) {
            issues.add(ImportIssue.error(
                    code, field, "row " + rowNo + ": " + field + " exceeds " + max + " characters"));
        }
    }

    private static void requirePublishable(
            AdmissionImportWriteRepository.BatchRow batch,
            List<AdmissionImportWriteRepository.StagedRow> records) {
        if (batch.recordCount() <= 0) {
            throw CatalogException.conflict("INVALID_STATE", "Batch has no staged records to publish");
        }
        if (batch.validCount() != batch.recordCount() || batch.invalidCount() != 0) {
            throw CatalogException.conflict(
                    "INVALID_STATE", "Batch counts are inconsistent: record_count must equal valid_count with no invalid rows");
        }
        if (records.size() != batch.recordCount()) {
            throw CatalogException.conflict(
                    "INVALID_STATE", "Staged row count does not match the batch record_count");
        }
        for (AdmissionImportWriteRepository.StagedRow row : records) {
            if (!"VALID".equals(row.validationStatus())) {
                throw CatalogException.conflict(
                        "INVALID_STATE", "Batch contains non-valid staged rows; refuse to publish");
            }
        }
    }

    /**
     * Re-runs the same deterministic rules used by validation on the staged
     * rows immediately before the first publish write. Staging status flags are
     * not trusted as the data contract once rows are approved.
     */
    private void requirePublishableData(List<AdmissionImportWriteRepository.StagedRow> records) {
        List<ImportRecordInput> inputs = new ArrayList<>(records.size());
        Set<Long> schoolIds = new LinkedHashSet<>();
        Set<Long> majorIds = new LinkedHashSet<>();
        for (AdmissionImportWriteRepository.StagedRow row : records) {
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
        if (result.invalidCount() == 0) {
            return;
        }
        for (AdmissionValidationEngine.ValidatedRecord record : result.records()) {
            for (ImportIssue issue : record.issues()) {
                if (ImportIssue.ERROR.equals(issue.severity())) {
                    throw CatalogException.conflict(
                            issue.code(), "row " + record.rowNo() + ": " + issue.message());
                }
            }
        }
        throw CatalogException.conflict("INVALID_STATE", "Staged rows failed publish-time validation");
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
                row.rejectedBy(), row.publishedBy(), row.rejectReason(), row.createdAt(), row.updatedAt(),
                row.validatedAt(), row.approvedAt(), row.rejectedAt(), row.publishedAt());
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
