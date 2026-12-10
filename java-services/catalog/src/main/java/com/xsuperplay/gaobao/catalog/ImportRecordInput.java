package com.xsuperplay.gaobao.catalog;

import com.fasterxml.jackson.annotation.JsonAnySetter;
import tools.jackson.databind.annotation.JsonDeserialize;
import tools.jackson.databind.annotation.JsonPOJOBuilder;

/** One staged row supplied by an operator on import creation. */
@JsonDeserialize(builder = ImportRecordInput.Builder.class)
public record ImportRecordInput(
        Long schoolId,
        Long majorId,
        String province,
        Integer year,
        String batch,
        String subjectType,
        Integer minScore,
        Double avgScore,
        Integer maxScore,
        Integer minRank,
        Integer planCount,
        String standardizedBatch) {

    /**
     * Strict JSON builder for the import boundary.
     *
     * Spring Boot disables {@code FAIL_ON_UNKNOWN_PROPERTIES} globally, so the
     * import DTOs opt into rejection here instead of changing every endpoint.
     * Explicit nulls for score fields are rejected distinctly from a missing
     * optional score: absence means "do not overwrite the stored value", while
     * an explicit null is ambiguous and therefore refused.
     */
    @JsonPOJOBuilder(withPrefix = "with")
    public static final class Builder {
        private Long schoolId;
        private Long majorId;
        private String province;
        private Integer year;
        private String batch;
        private String subjectType;
        private Integer minScore;
        private Double avgScore;
        private Integer maxScore;
        private Integer minRank;
        private Integer planCount;
        private String standardizedBatch;

        public Builder withSchoolId(Long value) {
            this.schoolId = value;
            return this;
        }

        public Builder withMajorId(Long value) {
            this.majorId = value;
            return this;
        }

        public Builder withProvince(String value) {
            this.province = value;
            return this;
        }

        public Builder withYear(Integer value) {
            this.year = value;
            return this;
        }

        public Builder withBatch(String value) {
            this.batch = value;
            return this;
        }

        public Builder withSubjectType(String value) {
            this.subjectType = value;
            return this;
        }

        public Builder withMinScore(Integer value) {
            this.minScore = requireNonNullScore("min_score", value);
            return this;
        }

        public Builder withAvgScore(Double value) {
            this.avgScore = requireNonNullScore("avg_score", value);
            return this;
        }

        public Builder withMaxScore(Integer value) {
            this.maxScore = requireNonNullScore("max_score", value);
            return this;
        }

        public Builder withMinRank(Integer value) {
            this.minRank = value;
            return this;
        }

        public Builder withPlanCount(Integer value) {
            this.planCount = value;
            return this;
        }

        public Builder withStandardizedBatch(String value) {
            this.standardizedBatch = value;
            return this;
        }

        @JsonAnySetter
        public Builder withUnknownField(String name, Object value) {
            throw new ImportPayloadException("UNKNOWN_IMPORT_FIELD", "Unknown import field '" + name + "'");
        }

        public ImportRecordInput build() {
            return new ImportRecordInput(
                    schoolId, majorId, province, year, batch, subjectType, minScore, avgScore, maxScore,
                    minRank, planCount, standardizedBatch);
        }

        private static <T> T requireNonNullScore(String field, T value) {
            if (value == null) {
                throw new ImportPayloadException(
                        "SCORE_EXPLICIT_NULL", field + " must not be null when the field is present");
            }
            return value;
        }
    }
}
