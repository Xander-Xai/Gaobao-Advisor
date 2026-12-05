package com.xsuperplay.gaobao.catalog;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertNotNull;

import java.util.List;
import org.junit.jupiter.api.Test;

class AdmissionValidationEngineTest {
    private final AdmissionValidationEngine engine = new AdmissionValidationEngine();

    private static ImportRecordInput valid() {
        return new ImportRecordInput(
                1L, 10L, "示例省", 2025, "本科一批", "物理",
                650, 660.0, 670, 1000, 5, null);
    }

    @Test
    void fullyValidRowPasses() {
        var result = engine.validate(List.of(valid()), java.util.Set.of(1L), java.util.Set.of(10L));
        assertEquals(1, result.validCount());
        assertEquals(0, result.invalidCount());
        assertEquals("VALID", result.records().get(0).status());
        assertEquals(List.of(), result.records().get(0).issues());
    }

    @Test
    void scoreOutsideRangeIsRejected() {
        var bad = new ImportRecordInput(
                1L, 10L, "示例省", 2025, "本科一批", "物理",
                800, 660.0, 900, 1000, 5, null);
        var result = engine.validate(List.of(bad), java.util.Set.of(1L), java.util.Set.of(10L));
        assertEquals(1, result.invalidCount());
        assertEquals(2, result.records().get(0).issues().stream()
                .filter(issue -> issue.code().equals("INVALID_SCORE_RANGE")).count());
    }

    @Test
    void requiredFieldsAndPlausibleYearAreEnforced() {
        var bad = new ImportRecordInput(
                1L, null, "  ", 1800, "  ", " ", null, null, null, null, null, null);
        var result = engine.validate(List.of(bad), java.util.Set.of(1L), java.util.Set.of());
        var codes = result.records().get(0).issues().stream().map(ImportIssue::code).toList();
        assertEquals(true, codes.contains("PROVINCE_REQUIRED"));
        assertEquals(true, codes.contains("INVALID_YEAR"));
        assertEquals(true, codes.contains("BATCH_REQUIRED"));
        assertEquals(true, codes.contains("SUBJECT_REQUIRED"));
    }

    @Test
    void duplicateBusinessKeyMarksBothRows() {
        var first = valid();
        var second = valid();
        var result = engine.validate(List.of(first, second), java.util.Set.of(1L), java.util.Set.of(10L));
        assertEquals(2, result.invalidCount());
        assertEquals(true, result.records().stream()
                .allMatch(row -> row.issues().stream()
                        .anyMatch(issue -> issue.code().equals("DUPLICATE_BUSINESS_KEY"))));
    }

    @Test
    void unknownReferencesAreRejected() {
        var result = engine.validate(List.of(valid()), java.util.Set.of(), java.util.Set.of());
        var codes = result.records().get(0).issues().stream().map(ImportIssue::code).toList();
        assertEquals(true, codes.contains("UNKNOWN_SCHOOL"));
        assertEquals(true, codes.contains("UNKNOWN_MAJOR"));
    }

    @Test
    void scoreOrderRankAndPlanAreChecked() {
        var bad = new ImportRecordInput(
                1L, 10L, "示例省", 2025, "本科一批", "物理",
                700, 600.0, 650, -5, -1, null);
        var result = engine.validate(List.of(bad), java.util.Set.of(1L), java.util.Set.of(10L));
        var codes = result.records().get(0).issues().stream().map(ImportIssue::code).toList();
        assertEquals(true, codes.contains("INVALID_SCORE_ORDER"));
        assertEquals(true, codes.contains("INVALID_RANK"));
        assertEquals(true, codes.contains("INVALID_PLAN_COUNT"));
        assertNotNull(result.records().get(0).status());
    }
}
