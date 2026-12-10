package com.xsuperplay.gaobao.catalog;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertNull;
import static org.junit.jupiter.api.Assertions.assertThrows;
import static org.junit.jupiter.api.Assertions.assertTrue;

import org.junit.jupiter.api.Test;
import tools.jackson.databind.DeserializationFeature;
import tools.jackson.databind.ObjectMapper;
import tools.jackson.databind.PropertyNamingStrategies;

class ImportPayloadStrictnessTest {
    private final ObjectMapper mapper = new ObjectMapper()
            .rebuild()
            .propertyNamingStrategy(PropertyNamingStrategies.SNAKE_CASE)
            .disable(DeserializationFeature.FAIL_ON_UNKNOWN_PROPERTIES)
            .build();

    @Test
    void unknownTopLevelFieldIsRejectedWithStableCode() {
        ImportPayloadException failure = payloadFailure(
                "{\"title\":\"b\",\"bogus\":1,\"records\":[]}");
        assertEquals("UNKNOWN_IMPORT_FIELD", failure.code());
    }

    @Test
    void unknownRecordFieldSuchAsSchoolIdTypoIsRejectedWithStableCode() {
        ImportPayloadException failure = payloadFailure("""
                {"title":"b","records":[{
                  "schoolId":1,"major_id":10,"province":"示例省","year":2025,
                  "batch":"本科一批","subject_type":"物理","min_score":650
                }]}
                """);
        assertEquals("UNKNOWN_IMPORT_FIELD", failure.code());
        assertTrue(failure.getMessage().contains("schoolId"));
    }

    @Test
    void explicitNullScoresAreRejectedAsScoreExplicitNull() {
        for (String field : new String[] {"min_score", "avg_score", "max_score"}) {
            String scoreType = "avg_score".equals(field) ? "660.0" : "650";
            String json = "{\"records\":[{"
                    + "\"school_id\":1,\"major_id\":10,\"province\":\"示例省\",\"year\":2025,"
                    + "\"batch\":\"本科一批\",\"subject_type\":\"物理\","
                    + "\"min_score\":" + ("min_score".equals(field) ? "null" : "650") + ","
                    + "\"avg_score\":" + ("avg_score".equals(field) ? "null" : "660.0") + ","
                    + "\"max_score\":" + ("max_score".equals(field) ? "null" : "670")
                    + "}]}";
            ImportPayloadException failure = payloadFailure(json);
            assertEquals("SCORE_EXPLICIT_NULL", failure.code(), field + " (" + scoreType + ")");
        }
    }

    @Test
    void absentOptionalScoresParseAsNullAndAbsentMinScoreParsesAsNull() {
        CreateImportBatchRequest request = mapper.readValue("""
                {"records":[{
                  "school_id":1,"major_id":10,"province":"示例省","year":2025,
                  "batch":"本科一批","subject_type":"物理"
                }]}
                """, CreateImportBatchRequest.class);
        ImportRecordInput record = request.records().get(0);
        assertNull(record.minScore());
        assertNull(record.avgScore());
        assertNull(record.maxScore());
    }

    @Test
    void completeRecordParses() {
        CreateImportBatchRequest request = mapper.readValue("""
                {"records":[{
                  "school_id":1,"major_id":10,"province":"示例省","year":2025,
                  "batch":"本科一批","subject_type":"物理","min_score":650,
                  "avg_score":660.0,"max_score":670,"min_rank":1000,"plan_count":5,
                  "standardized_batch":"本科批"
                }]}
                """, CreateImportBatchRequest.class);
        ImportRecordInput record = request.records().get(0);
        assertEquals(650, record.minScore());
        assertEquals(660.0, record.avgScore());
        assertEquals("本科批", record.standardizedBatch());
    }

    private ImportPayloadException payloadFailure(String json) {
        Exception thrown = assertThrows(Exception.class,
                () -> mapper.readValue(json, CreateImportBatchRequest.class));
        Throwable current = thrown;
        while (current != null) {
            if (current instanceof ImportPayloadException payload) {
                return payload;
            }
            current = current.getCause();
        }
        throw new AssertionError("Expected an ImportPayloadException cause", thrown);
    }
}
