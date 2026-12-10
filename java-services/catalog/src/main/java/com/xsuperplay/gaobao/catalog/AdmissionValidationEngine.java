package com.xsuperplay.gaobao.catalog;

import java.text.Normalizer;
import java.time.Year;
import java.util.ArrayList;
import java.util.HashMap;
import java.util.HashSet;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.Set;
import org.springframework.stereotype.Component;

/**
 * Pure, deterministic admission-import validation.
 *
 * No database dependency: the caller supplies the current set of known
 * school/major ids, which keeps the rules unit-testable and makes the publish
 * transaction the only place that touches {@code admission_scores}. The year
 * ceiling intentionally tracks the wall clock so future imports are rejected.
 */
@Component
public class AdmissionValidationEngine {
    static final int MIN_YEAR = 2000;
    /**
     * Align with the read API ({@link AdmissionQuery#MAX_SCORE}, 0..1000).
     * Province-specific scales (for example a 750-point province) are not
     * modeled yet; this only rejects values that cannot be a score at all.
     */
    static final int MAX_SCORE = AdmissionQuery.MAX_SCORE;

    public record ValidatedRecord(ImportRecordInput input, int rowNo, String status, List<ImportIssue> issues) {
        public boolean valid() {
            return "VALID".equals(status);
        }
    }

    public record ValidationResult(List<ValidatedRecord> records, int validCount, int invalidCount) {
    }

    public ValidationResult validate(
            List<ImportRecordInput> records,
            Set<Long> knownSchoolIds,
            Set<Long> knownMajorIds) {
        List<ImportRecordInput> normalized = new ArrayList<>(records.size());
        for (ImportRecordInput record : records) {
            normalized.add(normalizeRecord(record));
        }

        List<List<ImportIssue>> perRow = new ArrayList<>(normalized.size());
        Map<String, Integer> seen = new HashMap<>();
        Set<String> duplicates = new HashSet<>();

        for (int i = 0; i < normalized.size(); i++) {
            perRow.add(new ArrayList<>());
            String key = businessKey(normalized.get(i));
            int previous = seen.merge(key, 1, Integer::sum);
            if (previous > 1) {
                duplicates.add(key);
            }
        }

        List<ValidatedRecord> validated = new ArrayList<>(normalized.size());
        int validCount = 0;
        for (int i = 0; i < normalized.size(); i++) {
            ImportRecordInput record = normalized.get(i);
            List<ImportIssue> issues = perRow.get(i);
            validateRow(record, issued -> issues.add(issued));
            if (duplicates.contains(businessKey(record))) {
                issues.add(ImportIssue.error(
                        "DUPLICATE_BUSINESS_KEY", "business_key",
                        "Duplicate (school_id, major_id, province, year, batch, subject_type) inside this batch"));
            }
            if (record != null) {
                checkReference(record.schoolId(), knownSchoolIds, "school_id", "UNKNOWN_SCHOOL", issues);
                if (record.majorId() != null) {
                    checkReference(record.majorId(), knownMajorIds, "major_id", "UNKNOWN_MAJOR", issues);
                }
            }
            boolean valid = issues.stream().noneMatch(issue -> ImportIssue.ERROR.equals(issue.severity()));
            String status = valid ? "VALID" : "INVALID";
            if (valid) {
                validCount++;
            }
            validated.add(new ValidatedRecord(record, i + 1, status, List.copyOf(issues)));
        }
        return new ValidationResult(List.copyOf(validated), validCount, normalized.size() - validCount);
    }

    private static void validateRow(ImportRecordInput record, java.util.function.Consumer<ImportIssue> sink) {
        if (record == null) {
            sink.accept(ImportIssue.error("EMPTY_RECORD", "record", "Record is empty"));
            return;
        }
        if (record.schoolId() == null || record.schoolId() <= 0) {
            sink.accept(ImportIssue.error("SCHOOL_REQUIRED", "school_id", "school_id is required and positive"));
        }
        if (isBlank(record.province())) {
            sink.accept(ImportIssue.error("PROVINCE_REQUIRED", "province", "province is required"));
        } else if (record.province().length() > 20) {
            sink.accept(ImportIssue.error("PROVINCE_TOO_LONG", "province", "province exceeds 20 characters"));
        }
        int maxYear = Year.now().getValue() + 1;
        if (record.year() == null) {
            sink.accept(ImportIssue.error("YEAR_REQUIRED", "year", "year is required"));
        } else if (record.year() < MIN_YEAR || record.year() > maxYear) {
            sink.accept(ImportIssue.error(
                    "INVALID_YEAR", "year", "year must be between " + MIN_YEAR + " and " + maxYear));
        }
        if (isBlank(record.batch())) {
            sink.accept(ImportIssue.error("BATCH_REQUIRED", "batch", "batch is required"));
        } else if (record.batch().length() > 20) {
            sink.accept(ImportIssue.error("BATCH_TOO_LONG", "batch", "batch exceeds 20 characters"));
        }
        if (isBlank(record.subjectType())) {
            sink.accept(ImportIssue.error("SUBJECT_REQUIRED", "subject_type", "subject_type is required"));
        } else if (record.subjectType().length() > 10) {
            sink.accept(ImportIssue.error("SUBJECT_TOO_LONG", "subject_type", "subject_type exceeds 10 characters"));
        }
        if (record.standardizedBatch() != null && record.standardizedBatch().length() > 20) {
            sink.accept(ImportIssue.error(
                    "STANDARDIZED_BATCH_TOO_LONG", "standardized_batch",
                    "standardized_batch exceeds 20 characters"));
        }
        if (record.minScore() == null) {
            sink.accept(ImportIssue.error("SCORE_REQUIRED", "min_score", "min_score is required"));
        }
        checkScore(record.minScore(), "min_score", sink);
        checkScore(record.avgScore(), "avg_score", sink);
        checkScore(record.maxScore(), "max_score", sink);
        checkOrder(record.minScore(), record.avgScore(), "min_score", "avg_score", sink);
        checkOrder(record.avgScore(), record.maxScore(), "avg_score", "max_score", sink);
        checkOrder(record.minScore(), record.maxScore(), "min_score", "max_score", sink);
        if (record.minRank() != null && record.minRank() < 0) {
            sink.accept(ImportIssue.error("INVALID_RANK", "min_rank", "min_rank must be zero or positive"));
        }
        if (record.planCount() != null && record.planCount() < 0) {
            sink.accept(ImportIssue.error("INVALID_PLAN_COUNT", "plan_count", "plan_count must be zero or positive"));
        }
        if (record.majorId() != null && record.majorId() <= 0) {
            sink.accept(ImportIssue.error("INVALID_MAJOR_ID", "major_id", "major_id must be positive"));
        }
        // The catalog has no school-major relation table, so an import cannot
        // verify that a major is offered by a given school yet. Existence checks
        // for both sides are the strongest check available today.
    }

    private static void checkScore(Number value, String field, java.util.function.Consumer<ImportIssue> sink) {
        if (value == null) {
            return;
        }
        double numeric = value.doubleValue();
        if (numeric < 0 || numeric > MAX_SCORE) {
            sink.accept(ImportIssue.error(
                    "INVALID_SCORE_RANGE", field, field + " must be between 0 and " + MAX_SCORE));
        }
    }

    private static void checkOrder(
            Number lower,
            Number upper,
            String lowerField,
            String upperField,
            java.util.function.Consumer<ImportIssue> sink) {
        if (lower == null || upper == null) {
            return;
        }
        if (lower.doubleValue() > upper.doubleValue()) {
            sink.accept(ImportIssue.error(
                    "INVALID_SCORE_ORDER", lowerField, lowerField + " must not exceed " + upperField));
        }
    }

    private static void checkReference(
            Long id, Set<Long> known, String field, String code, List<ImportIssue> issues) {
        if (id == null || id <= 0) {
            return;
        }
        if (known == null || !known.contains(id)) {
            issues.add(ImportIssue.error(code, field, field + " " + id + " does not exist"));
        }
    }

    static ImportRecordInput normalizeRecord(ImportRecordInput record) {
        if (record == null) {
            return null;
        }
        return new ImportRecordInput(
                record.schoolId(),
                record.majorId(),
                normalize(record.province()),
                record.year(),
                normalize(record.batch()),
                normalize(record.subjectType()),
                record.minScore(),
                record.avgScore(),
                record.maxScore(),
                record.minRank(),
                record.planCount(),
                blankToNull(normalize(record.standardizedBatch())));
    }

    static String normalize(String value) {
        return value == null ? null : Normalizer.normalize(value.trim(), Normalizer.Form.NFKC);
    }

    private static String blankToNull(String value) {
        return value == null || value.isEmpty() ? null : value;
    }

    private static String businessKey(ImportRecordInput record) {
        if (record == null) {
            return "null";
        }
        return String.join("|",
                String.valueOf(record.schoolId()),
                String.valueOf(record.majorId()),
                key(record.province()),
                String.valueOf(record.year()),
                key(record.batch()),
                key(record.subjectType()));
    }

    /**
     * MySQL's {@code utf8mb4_unicode_ci} compares these columns case-insensitively
     * (and normalizes width), so the in-memory duplicate key does the same.
     */
    private static String key(String value) {
        String normalized = normalize(value);
        return normalized == null ? "" : normalized.toLowerCase(Locale.ROOT);
    }

    private static boolean isBlank(String value) {
        return value == null || value.trim().isEmpty();
    }
}
