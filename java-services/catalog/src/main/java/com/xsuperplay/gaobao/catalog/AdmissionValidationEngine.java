package com.xsuperplay.gaobao.catalog;

import java.util.ArrayList;
import java.util.HashMap;
import java.util.HashSet;
import java.util.List;
import java.util.Map;
import java.util.Set;
import org.springframework.stereotype.Component;

/**
 * Pure, deterministic admission-import validation.
 *
 * No database or clock dependency: the caller supplies the current set of
 * known school/major ids, which keeps the rules unit-testable and makes the
 * publish transaction the only place that touches {@code admission_scores}.
 */
@Component
public class AdmissionValidationEngine {
    static final int MIN_YEAR = 2000;
    static final int MAX_YEAR = 2100;
    static final int MAX_SCORE = 750;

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
        List<List<ImportIssue>> perRow = new ArrayList<>(records.size());
        Map<String, Integer> seen = new HashMap<>();
        Set<String> duplicates = new HashSet<>();

        for (int i = 0; i < records.size(); i++) {
            ImportRecordInput record = records.get(i);
            perRow.add(new ArrayList<>());
            String key = businessKey(record);
            int previous = seen.merge(key, 1, Integer::sum);
            if (previous > 1) {
                duplicates.add(key);
            }
        }

        List<ValidatedRecord> validated = new ArrayList<>(records.size());
        int validCount = 0;
        for (int i = 0; i < records.size(); i++) {
            ImportRecordInput record = records.get(i);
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
        return new ValidationResult(List.copyOf(validated), validCount, records.size() - validCount);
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
        } else if (record.province().trim().length() > 20) {
            sink.accept(ImportIssue.error("PROVINCE_TOO_LONG", "province", "province exceeds 20 characters"));
        }
        if (record.year() == null) {
            sink.accept(ImportIssue.error("YEAR_REQUIRED", "year", "year is required"));
        } else if (record.year() < MIN_YEAR || record.year() > MAX_YEAR) {
            sink.accept(ImportIssue.error(
                    "INVALID_YEAR", "year", "year must be between " + MIN_YEAR + " and " + MAX_YEAR));
        }
        if (isBlank(record.batch())) {
            sink.accept(ImportIssue.error("BATCH_REQUIRED", "batch", "batch is required"));
        } else if (record.batch().trim().length() > 20) {
            sink.accept(ImportIssue.error("BATCH_TOO_LONG", "batch", "batch exceeds 20 characters"));
        }
        if (isBlank(record.subjectType())) {
            sink.accept(ImportIssue.error("SUBJECT_REQUIRED", "subject_type", "subject_type is required"));
        } else if (record.subjectType().trim().length() > 10) {
            sink.accept(ImportIssue.error("SUBJECT_TOO_LONG", "subject_type", "subject_type exceeds 10 characters"));
        }
        checkScore(record.minScore(), "min_score", sink);
        checkScore(record.avgScore(), "avg_score", sink);
        checkScore(record.maxScore(), "max_score", sink);
        if (record.minScore() != null && record.maxScore() != null && record.minScore() > record.maxScore()) {
            sink.accept(ImportIssue.error(
                    "INVALID_SCORE_ORDER", "min_score", "min_score must not exceed max_score"));
        }
        if (record.minRank() != null && record.minRank() < 0) {
            sink.accept(ImportIssue.error("INVALID_RANK", "min_rank", "min_rank must be zero or positive"));
        }
        if (record.planCount() != null && record.planCount() < 0) {
            sink.accept(ImportIssue.error("INVALID_PLAN_COUNT", "plan_count", "plan_count must be zero or positive"));
        }
        if (record.majorId() != null && record.majorId() <= 0) {
            sink.accept(ImportIssue.error("INVALID_MAJOR_ID", "major_id", "major_id must be positive"));
        }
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

    private static void checkReference(
            Long id, Set<Long> known, String field, String code, List<ImportIssue> issues) {
        if (id == null || id <= 0) {
            return;
        }
        if (known == null || !known.contains(id)) {
            issues.add(ImportIssue.error(code, field, field + " " + id + " does not exist"));
        }
    }

    private static String businessKey(ImportRecordInput record) {
        if (record == null) {
            return "null";
        }
        return String.join("|",
                String.valueOf(record.schoolId()),
                String.valueOf(record.majorId()),
                normalize(record.province()),
                String.valueOf(record.year()),
                normalize(record.batch()),
                normalize(record.subjectType()));
    }

    private static String normalize(String value) {
        return value == null ? "" : value.trim();
    }

    private static boolean isBlank(String value) {
        return value == null || value.trim().isEmpty();
    }
}
