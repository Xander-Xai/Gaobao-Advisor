package com.xsuperplay.gaobao.catalog;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertThrows;
import static org.mockito.ArgumentMatchers.any;
import static org.mockito.ArgumentMatchers.anyInt;
import static org.mockito.ArgumentMatchers.anyLong;
import static org.mockito.ArgumentMatchers.anyString;
import static org.mockito.ArgumentMatchers.eq;
import static org.mockito.Mockito.mock;
import static org.mockito.Mockito.never;
import static org.mockito.Mockito.verify;
import static org.mockito.Mockito.when;

import java.util.List;
import java.util.Optional;
import java.util.Set;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.springframework.dao.DuplicateKeyException;
import tools.jackson.databind.ObjectMapper;

class AdmissionImportServiceTest {
    private AdmissionImportWriteRepository repository;
    private AdmissionImportService service;
    private final ObjectMapper mapper = new ObjectMapper();
    private final AdminPrincipal operator = new AdminPrincipal("olga", "operator");

    @BeforeEach
    void setUp() {
        repository = mock(AdmissionImportWriteRepository.class);
        service = new AdmissionImportService(repository, new AdmissionValidationEngine(), mapper);
    }

    private static CreateImportBatchRequest request() {
        return new CreateImportBatchRequest("batch", "note", List.of(new ImportRecordInput(
                1L, 10L, "示例省", 2025, "本科一批", "物理", 650, 660.0, 670, 1000, 5, null)));
    }

    private static AdmissionImportWriteRepository.BatchRow batch(long id, String state, int version) {
        return batch(id, state, version, 1, 0, 0);
    }

    private static AdmissionImportWriteRepository.BatchRow batch(
            long id, String state, int version, int recordCount, int validCount, int invalidCount) {
        return new AdmissionImportWriteRepository.BatchRow(
                id, "batch", "note", state, version, recordCount, validCount, invalidCount, "olga",
                null, null, null, null, null, "2026-12-06T00:00:00Z", "2026-12-06T00:00:00Z",
                null, null, null, null);
    }

    private static AdmissionImportWriteRepository.StagedRow staged(
            long id, Long schoolId, Long majorId, String status) {
        return staged(id, schoolId, majorId, status, 650, 660.0, 670);
    }

    private static AdmissionImportWriteRepository.StagedRow staged(
            long id, Long schoolId, Long majorId, String status,
            Integer minScore, Double avgScore, Integer maxScore) {
        return new AdmissionImportWriteRepository.StagedRow(
                id, (int) id, schoolId, majorId, "示例省", 2025, "本科一批", null, "物理",
                minScore, avgScore, maxScore, 1000, 5, status, null);
    }

    @Test
    void missingIdempotencyKeyIsRejectedBeforeAnyWrite() {
        var failure = assertThrows(CatalogException.class,
                () -> service.create(request(), "  ", operator, null));
        assertEquals("IDEMPOTENCY_KEY_REQUIRED", failure.code());
        verify(repository, never()).insertRequest(anyString(), anyString(), anyString());
    }

    @Test
    void sameKeyDifferentHashConflictsWithoutSideEffects() {
        when(repository.findRequest("key-1", "olga")).thenReturn(Optional.of(
                new AdmissionImportWriteRepository.RequestRow(1, "key-1", "0".repeat(64), 5L, "olga")));

        var failure = assertThrows(CatalogException.class,
                () -> service.create(request(), "key-1", operator, null));
        assertEquals("IDEMPOTENCY_CONFLICT", failure.code());
        assertEquals(409, failure.status().value());
        verify(repository, never()).insertRequest(anyString(), anyString(), anyString());
        verify(repository, never()).insertBatch(any(), any(), any(), any());
    }

    @Test
    void sameKeySameHashReplaysWithoutDuplicateSideEffects() {
        CreateImportBatchRequest request = request();
        String hash = service.requestHash(request);
        when(repository.findRequest("key-1", "olga")).thenReturn(Optional.of(
                new AdmissionImportWriteRepository.RequestRow(1, "key-1", hash, 7L, "olga")));
        when(repository.findBatch(7)).thenReturn(Optional.of(batch(7, "DRAFT", 0)));
        when(repository.findRecords(7)).thenReturn(List.of());

        var detail = service.create(request, "key-1", operator, null);

        assertEquals(7L, detail.batch().id());
        assertEquals("DRAFT", detail.batch().state());
        verify(repository, never()).insertRequest(anyString(), anyString(), anyString());
        verify(repository, never()).insertBatch(any(), any(), any(), any());
        verify(repository, never()).insertRecord(anyLong(), anyInt(), any());
    }

    @Test
    void freshCreateClaimsKeyThenStagesRows() {
        when(repository.findRequest("key-2", "olga")).thenReturn(Optional.empty());
        when(repository.insertRequest("key-2", service.requestHash(request()), "olga")).thenReturn(11L);
        when(repository.insertBatch("batch", "note", "DRAFT", "olga")).thenReturn(9L);
        when(repository.findBatch(9)).thenReturn(Optional.of(batch(9, "DRAFT", 0)));
        when(repository.findRecords(9)).thenReturn(List.of());

        var detail = service.create(request(), "key-2", operator, null);

        assertEquals(9L, detail.batch().id());
        verify(repository).insertRecord(eq(9L), eq(1), any(ImportRecordInput.class));
        verify(repository).bindRequest(11L, 9L);
        verify(repository).insertAudit(anyString(), eq("olga"), eq("operator"),
                eq("admission_import.create"), eq("admission_import_batch"), eq("9"), eq("SUCCESS"), anyString());
    }

    @Test
    void crossActorIdempotencyKeyConflictDoesNotReplayOtherActorsBatch() {
        when(repository.findRequest("shared", "olga")).thenReturn(Optional.empty());
        when(repository.insertRequest(eq("shared"), anyString(), eq("olga")))
                .thenThrow(new DuplicateKeyException("duplicate idempotency key"));

        var failure = assertThrows(CatalogException.class,
                () -> service.create(request(), "shared", operator, null));

        assertEquals("IDEMPOTENCY_KEY_IN_USE", failure.code());
        assertEquals(409, failure.status().value());
        verify(repository, never()).insertBatch(any(), any(), any(), any());
        verify(repository, never()).findBatch(anyLong());
    }

    @Test
    void invalidRowsAreRejectedBeforeStagingWithoutDatabaseWrites() {
        CreateImportBatchRequest invalid = new CreateImportBatchRequest("batch", "note", List.of(
                new ImportRecordInput(null, 10L, "示例省", 2025, "本科一批", "物理", 650, 660.0, 670, 1000, 5, null),
                new ImportRecordInput(1L, 10L, "x".repeat(21), 2025, "本科一批", "物理", 650, 660.0, 670, 1000, 5, null)));
        when(repository.findRequest("bad", "olga")).thenReturn(Optional.empty());

        var failure = assertThrows(CatalogException.class,
                () -> service.create(invalid, "bad", operator, null));

        assertEquals("INVALID_IMPORT_RECORD", failure.code());
        assertEquals(400, failure.status().value());
        verify(repository, never()).insertRequest(anyString(), anyString(), anyString());
        verify(repository, never()).insertBatch(any(), any(), any(), any());
    }

    @Test
    void preValidationFlagsNullRecordMissingSchoolAndOverlongFields() {
        List<ImportIssue> issues = AdmissionImportService.preValidateRecords(java.util.Arrays.asList(
                null,
                new ImportRecordInput(null, 10L, "示例省", 2025, "本科一批", "物理", 650, 660.0, 670, 1000, 5, null),
                new ImportRecordInput(1L, 10L, "x".repeat(21), 2025, "y".repeat(21), "z".repeat(11), 650, 660.0, 670, 1000, 5, "w".repeat(21))));

        Set<String> codes = issues.stream().map(ImportIssue::code).collect(java.util.stream.Collectors.toSet());
        assertEquals(true, codes.contains("EMPTY_RECORD"));
        assertEquals(true, codes.contains("SCHOOL_REQUIRED"));
        assertEquals(true, codes.contains("PROVINCE_TOO_LONG"));
        assertEquals(true, codes.contains("BATCH_TOO_LONG"));
        assertEquals(true, codes.contains("SUBJECT_TOO_LONG"));
        assertEquals(true, codes.contains("STANDARDIZED_BATCH_TOO_LONG"));
    }

    @Test
    void publishBeforeApprovalIsRejected() {
        when(repository.findBatch(3)).thenReturn(Optional.of(batch(3, "VALIDATED", 2)));
        var failure = assertThrows(CatalogException.class,
                () -> service.publish(3, new AdminPrincipal("paul", "publisher"), null));
        assertEquals("INVALID_TRANSITION", failure.code());
    }

    @Test
    void approveBeforeValidationIsRejected() {
        when(repository.findBatch(4)).thenReturn(Optional.of(batch(4, "DRAFT", 0)));
        var failure = assertThrows(CatalogException.class,
                () -> service.approve(4, new AdminPrincipal("rita", "reviewer"), null));
        assertEquals("INVALID_TRANSITION", failure.code());
    }

    @Test
    void publishRejectsBatchWithoutRecords() {
        when(repository.findBatch(5)).thenReturn(Optional.of(batch(5, "APPROVED", 3, 0, 0, 0)));
        when(repository.findRecords(5)).thenReturn(List.of());

        var failure = assertThrows(CatalogException.class,
                () -> service.publish(5, new AdminPrincipal("paul", "publisher"), null));

        assertEquals("INVALID_STATE", failure.code());
        verify(repository, never()).markPublished(anyLong(), anyString(), anyInt(), anyString());
        verify(repository, never()).upsertAdmissionScore(any());
    }

    @Test
    void publishRejectsInconsistentCounts() {
        when(repository.findBatch(6)).thenReturn(Optional.of(batch(6, "APPROVED", 3, 2, 1, 1)));
        when(repository.findRecords(6)).thenReturn(List.of(staged(1, 1L, 10L, "VALID"), staged(2, 1L, 10L, "VALID")));

        var failure = assertThrows(CatalogException.class,
                () -> service.publish(6, new AdminPrincipal("paul", "publisher"), null));

        assertEquals("INVALID_STATE", failure.code());
        verify(repository, never()).markPublished(anyLong(), anyString(), anyInt(), anyString());
    }

    @Test
    void publishRechecksSchoolReferences() {
        when(repository.findBatch(8)).thenReturn(Optional.of(batch(8, "APPROVED", 3, 1, 1, 0)));
        when(repository.findRecords(8)).thenReturn(List.of(staged(1, 999L, 10L, "VALID")));
        when(repository.existingSchoolIds(any())).thenReturn(Set.of());

        var failure = assertThrows(CatalogException.class,
                () -> service.publish(8, new AdminPrincipal("paul", "publisher"), null));

        assertEquals("UNKNOWN_SCHOOL", failure.code());
        verify(repository, never()).markPublished(anyLong(), anyString(), anyInt(), anyString());
    }

    @Test
    void publishRejectsIncompleteStagedScoresBeforeAnyWrite() {
        when(repository.findBatch(30)).thenReturn(Optional.of(batch(30, "APPROVED", 3, 1, 1, 0)));
        when(repository.findRecords(30)).thenReturn(List.of(staged(1, 1L, 10L, "VALID", null, 660.0, 670)));
        when(repository.existingSchoolIds(any())).thenReturn(Set.of(1L));
        when(repository.existingMajorIds(any())).thenReturn(Set.of(10L));

        var failure = assertThrows(CatalogException.class,
                () -> service.publish(30, new AdminPrincipal("paul", "publisher"), null));

        assertEquals("SCORE_REQUIRED", failure.code());
        assertEquals(409, failure.status().value());
        verify(repository, never()).markPublished(anyLong(), anyString(), anyInt(), anyString());
        verify(repository, never()).upsertAdmissionScore(any());
        verify(repository, never()).insertPublishLog(anyLong(), anyString(), anyInt(), anyInt(), anyInt(), anyString());
    }

    @Test
    void publishRejectsInvalidStagedScoresBeforeAnyWrite() {
        when(repository.findBatch(31)).thenReturn(Optional.of(batch(31, "APPROVED", 3, 1, 1, 0)));
        when(repository.findRecords(31)).thenReturn(List.of(staged(1, 1L, 10L, "VALID", 950, 1001.0, 1002)));
        when(repository.existingSchoolIds(any())).thenReturn(Set.of(1L));
        when(repository.existingMajorIds(any())).thenReturn(Set.of(10L));

        var failure = assertThrows(CatalogException.class,
                () -> service.publish(31, new AdminPrincipal("paul", "publisher"), null));

        assertEquals("INVALID_SCORE_RANGE", failure.code());
        assertEquals(409, failure.status().value());
        verify(repository, never()).markPublished(anyLong(), anyString(), anyInt(), anyString());
        verify(repository, never()).upsertAdmissionScore(any());
    }

    @Test
    void publishSucceedsWithCompleteValidatedData() {
        when(repository.findBatch(32)).thenReturn(Optional.of(batch(32, "APPROVED", 3, 1, 1, 0)));
        when(repository.findRecords(32)).thenReturn(List.of(staged(1, 1L, 10L, "VALID")));
        when(repository.existingSchoolIds(any())).thenReturn(Set.of(1L));
        when(repository.existingMajorIds(any())).thenReturn(Set.of(10L));
        when(repository.markPublished(32, "APPROVED", 3, "paul")).thenReturn(1);
        when(repository.upsertAdmissionScore(any())).thenReturn(1);

        PublishOutcome outcome = service.publish(32, new AdminPrincipal("paul", "publisher"), "req-32");

        assertEquals("PUBLISHED", outcome.state());
        assertEquals(1, outcome.publishedRecords());
        assertEquals(1, outcome.insertedCount());
        assertEquals(0, outcome.updatedCount());
        verify(repository).upsertAdmissionScore(any());
        verify(repository).insertPublishLog(eq(32L), eq("paul"), eq(1), eq(1), eq(0), anyString());
        verify(repository).insertAudit(eq("req-32"), eq("paul"), eq("publisher"),
                eq("admission_import.publish"), eq("admission_import_batch"), eq("32"),
                eq("PUBLISHED"), anyString());
    }

    @Test
    void publishCountsExistingUnchangedRowAsUpdatedNotInserted() {
        when(repository.findBatch(33)).thenReturn(Optional.of(batch(33, "APPROVED", 3, 1, 1, 0)));
        when(repository.findRecords(33)).thenReturn(List.of(staged(1, 1L, 10L, "VALID")));
        when(repository.existingSchoolIds(any())).thenReturn(Set.of(1L));
        when(repository.existingMajorIds(any())).thenReturn(Set.of(10L));
        when(repository.markPublished(33, "APPROVED", 3, "paul")).thenReturn(1);
        when(repository.admissionScoreExists(any())).thenReturn(true);
        // useAffectedRows=false (Connector/J default) can report 1 for an
        // unchanged ON DUPLICATE KEY UPDATE. It must still be an update.
        when(repository.upsertAdmissionScore(any())).thenReturn(1);

        PublishOutcome outcome = service.publish(33, new AdminPrincipal("paul", "publisher"), "req-33");

        assertEquals(0, outcome.insertedCount());
        assertEquals(1, outcome.updatedCount());
        verify(repository).insertPublishLog(eq(33L), eq("paul"), eq(1), eq(0), eq(1), anyString());
    }

    @Test
    void publishCountsZeroAffectedNewKeyFromPreflightAsUpdateOnlyOnRace() {
        when(repository.findBatch(34)).thenReturn(Optional.of(batch(34, "APPROVED", 3, 1, 1, 0)));
        when(repository.findRecords(34)).thenReturn(List.of(staged(1, 1L, 10L, "VALID")));
        when(repository.existingSchoolIds(any())).thenReturn(Set.of(1L));
        when(repository.existingMajorIds(any())).thenReturn(Set.of(10L));
        when(repository.markPublished(34, "APPROVED", 3, "paul")).thenReturn(1);
        when(repository.admissionScoreExists(any())).thenReturn(false);
        when(repository.upsertAdmissionScore(any())).thenReturn(2);

        PublishOutcome outcome = service.publish(34, new AdminPrincipal("paul", "publisher"), "req-34");

        assertEquals(0, outcome.insertedCount());
        assertEquals(1, outcome.updatedCount());
    }

    @Test
    void republishOfPublishedBatchReplaysLogWithoutWrites() {
        when(repository.findBatch(12)).thenReturn(Optional.of(batch(12, "PUBLISHED", 4)));
        when(repository.findPublishAuditRequestId(12)).thenReturn(Optional.of("retry-1"));
        when(repository.findPublishLog(12)).thenReturn(Optional.of(
                new AdmissionImportWriteRepository.PublishLogRow(2, 1, 1)));

        PublishOutcome outcome = service.publish(
                12, new AdminPrincipal("paul", "publisher"), "retry-1");

        assertEquals(12L, outcome.batchId());
        assertEquals("PUBLISHED", outcome.state());
        assertEquals(2, outcome.publishedRecords());
        assertEquals(1, outcome.insertedCount());
        assertEquals(1, outcome.updatedCount());
        verify(repository, never()).markPublished(anyLong(), anyString(), anyInt(), anyString());
        verify(repository, never()).upsertAdmissionScore(any());
        verify(repository, never()).insertPublishLog(anyLong(), anyString(), anyInt(), anyInt(), anyInt(), anyString());
        verify(repository, never()).insertAudit(
                anyString(), anyString(), anyString(), anyString(), anyString(), anyString(), anyString(), anyString());
    }

    @Test
    void republishWithNewRequestIdKeepsConcurrencyContract() {
        when(repository.findBatch(13)).thenReturn(Optional.of(batch(13, "PUBLISHED", 4)));
        when(repository.findPublishAuditRequestId(13)).thenReturn(Optional.of("retry-1"));

        var failure = assertThrows(CatalogException.class,
                () -> service.publish(13, new AdminPrincipal("paul", "publisher"), "another-request"));

        assertEquals("PUBLISH_ALREADY_COMMITTED", failure.code());
        assertEquals(409, failure.status().value());
        verify(repository, never()).findPublishLog(anyLong());
        verify(repository, never()).upsertAdmissionScore(any());
        verify(repository, never()).insertPublishLog(anyLong(), anyString(), anyInt(), anyInt(), anyInt(), anyString());
    }

    @Test
    void rejectClosesDraftAndValidationFailedBatches() {
        when(repository.findBatch(20))
                .thenReturn(Optional.of(batch(20, "DRAFT", 0)))
                .thenReturn(Optional.of(batch(20, "REJECTED", 1)));
        when(repository.reject(20, "DRAFT", 0, "rita", "duplicate batch")).thenReturn(1);
        when(repository.findRecords(20)).thenReturn(List.of());

        var detail = service.reject(20, "duplicate batch", new AdminPrincipal("rita", "reviewer"), null);

        assertEquals("REJECTED", detail.batch().state());
        verify(repository).reject(20, "DRAFT", 0, "rita", "duplicate batch");
        verify(repository, never()).markPublished(anyLong(), anyString(), anyInt(), anyString());

        when(repository.findBatch(21))
                .thenReturn(Optional.of(batch(21, "VALIDATION_FAILED", 2)))
                .thenReturn(Optional.of(batch(21, "REJECTED", 3)));
        when(repository.reject(21, "VALIDATION_FAILED", 2, "rita", null)).thenReturn(1);
        when(repository.findRecords(21)).thenReturn(List.of());

        var failed = service.reject(21, null, new AdminPrincipal("rita", "reviewer"), null);
        assertEquals("REJECTED", failed.batch().state());
        verify(repository).reject(21, "VALIDATION_FAILED", 2, "rita", null);
    }
}
