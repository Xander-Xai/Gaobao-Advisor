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

import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.util.List;
import java.util.Optional;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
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

    private String hash(CreateImportBatchRequest request) {
        try {
            byte[] digest = MessageDigest.getInstance("SHA-256").digest(mapper.writeValueAsBytes(request));
            StringBuilder sb = new StringBuilder();
            for (byte b : digest) {
                sb.append(String.format("%02x", b));
            }
            return sb.toString();
        } catch (Exception exc) {
            throw new IllegalStateException(exc);
        }
    }

    private static AdmissionImportWriteRepository.BatchRow batch(long id, String state, int version) {
        return new AdmissionImportWriteRepository.BatchRow(
                id, "batch", "note", state, version, 1, 0, 0, "olga",
                null, null, null, null, "2026-12-06T00:00:00Z", "2026-12-06T00:00:00Z",
                null, null, null);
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
        when(repository.findRequest("key-1")).thenReturn(Optional.of(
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
        String hash = hash(request);
        when(repository.findRequest("key-1")).thenReturn(Optional.of(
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
        when(repository.findRequest("key-2")).thenReturn(Optional.empty());
        when(repository.insertRequest("key-2", hash(request()), "olga")).thenReturn(11L);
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
}
