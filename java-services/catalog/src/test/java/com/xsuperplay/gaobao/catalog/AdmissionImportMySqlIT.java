package com.xsuperplay.gaobao.catalog;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertNotNull;
import static org.junit.jupiter.api.Assertions.assertThrows;
import static org.junit.jupiter.api.Assertions.assertTrue;
import static org.mockito.ArgumentMatchers.any;
import static org.mockito.Mockito.doAnswer;
import static org.mockito.Mockito.never;
import static org.mockito.Mockito.times;
import static org.mockito.Mockito.verify;

import java.net.URI;
import java.net.http.HttpClient;
import java.net.http.HttpRequest;
import java.net.http.HttpResponse;
import java.nio.charset.StandardCharsets;
import java.time.Duration;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.concurrent.CountDownLatch;
import java.util.concurrent.CyclicBarrier;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import java.util.concurrent.Future;
import java.util.concurrent.TimeUnit;
import javax.sql.DataSource;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.beans.factory.annotation.Qualifier;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.boot.test.web.server.LocalServerPort;
import org.springframework.dao.DataAccessException;
import org.springframework.jdbc.core.namedparam.NamedParameterJdbcTemplate;
import org.springframework.test.context.DynamicPropertyRegistry;
import org.springframework.test.context.DynamicPropertySource;
import org.springframework.test.context.bean.override.mockito.MockitoSpyBean;
import tools.jackson.databind.JsonNode;
import tools.jackson.databind.ObjectMapper;

/**
 * Real MySQL 8.4 integration test for the admissions-import closed loop.
 *
 * Requires the container described in the task:
 * {@code docker run -d --name gb-java-mysql -e MYSQL_ROOT_PASSWORD=testroot
 * -e MYSQL_DATABASE=gaobao -p 127.0.0.1:13306:3306 mysql:8.4} with Alembic
 * applied. It is named {@code *IT} on purpose so the default {@code mvn test}
 * unit run does not require a database.
 */
@SpringBootTest(webEnvironment = SpringBootTest.WebEnvironment.RANDOM_PORT, properties = {
        "spring.datasource.url=jdbc:mysql://127.0.0.1:13306/gaobao?useUnicode=true&characterEncoding=utf8"
                + "&allowPublicKeyRetrieval=true&useSSL=false&serverTimezone=UTC",
        "spring.datasource.username=root",
        "spring.datasource.password=testroot",
        "spring.datasource.hikari.maximum-pool-size=5",
        "CATALOG_WRITE_JDBC_URL=jdbc:mysql://127.0.0.1:13306/gaobao?useUnicode=true&characterEncoding=utf8"
                + "&allowPublicKeyRetrieval=true&useSSL=false&serverTimezone=UTC",
        "CATALOG_WRITE_USER=root",
        "CATALOG_WRITE_PASSWORD=testroot",
        "CATALOG_WRITE_POOL_SIZE=8"
})
class AdmissionImportMySqlIT {
    private static final String BASE = "/api/v1/admin/admissions/import-batches";
    private static final String OP = "op-token";
    private static final String REV = "rev-token";
    private static final String PUB = "pub-token";
    private static final String VIEW = "view-token";
    private static final String TOKENS = """
            {"op-token":{"actor":"olga","role":"operator"},
             "rev-token":{"actor":"rita","role":"reviewer"},
             "pub-token":{"actor":"paul","role":"publisher"},
             "view-token":{"actor":"vic","role":"viewer"}}
            """;

    @DynamicPropertySource
    static void adminTokens(DynamicPropertyRegistry registry) {
        registry.add("CATALOG_ADMIN_TOKENS", () -> TOKENS);
    }

    @LocalServerPort int port;
    @Autowired ObjectMapper objectMapper;
    @Autowired AdmissionImportService importService;
    @Autowired AdmissionsService admissionsService;
    @Autowired @Qualifier("writeJdbcTemplate") NamedParameterJdbcTemplate writeJdbc;
    @Autowired @Qualifier("dataSource") DataSource readDataSource;
    @MockitoSpyBean AdmissionImportWriteRepository writeRepository;

    private final HttpClient http = HttpClient.newHttpClient();
    private final AdminPrincipal reviewer = new AdminPrincipal("rita", "reviewer");
    private final AdminPrincipal publisher = new AdminPrincipal("paul", "publisher");

    @BeforeEach
    void resetDatabase() {
        var jdbc = writeJdbc.getJdbcTemplate();
        jdbc.execute("DROP TRIGGER IF EXISTS trg_test_fail_publish_log");
        jdbc.execute("DELETE FROM admission_publish_log");
        jdbc.execute("DELETE FROM admission_import_records");
        jdbc.execute("DELETE FROM admission_import_requests");
        jdbc.execute("DELETE FROM admission_import_batches");
        jdbc.execute("DELETE FROM operation_audit_logs");
        jdbc.execute("DELETE FROM admission_scores");
        jdbc.execute("DELETE FROM enrollment_plans");
        jdbc.execute("DELETE FROM subject_rankings");
        jdbc.execute("DELETE FROM schools");
        jdbc.execute("DELETE FROM majors");
        jdbc.update("""
                INSERT INTO schools
                  (id, name, province, city, level, school_type, ranking, is_985, is_211,
                   is_double_first_class, special_type, data_source_note)
                VALUES
                  (1, '集成测试大学', '示例省', '示例市', '本科', '综合', NULL, 0, 0, 0, NULL, 'integration'),
                  (2, '集成测试学院', '示例省', '示例市', '本科', '理工', NULL, 0, 0, 0, NULL, 'integration')
                """);
        jdbc.update("""
                INSERT INTO majors (id, name, category, sub_category, education_level, is_hot)
                VALUES (10, '计算机科学与技术', '工学', '计算机类', '本科', 1)
                """);
    }

    // ------------------------------------------------------------------- cases

    @Test
    void legalImportIsInvisibleUntilPublishedThenReadable() throws Exception {
        long id = createViaHttp(OP, "legal-1", request(
                row(1L, 10L, "示例省", 2025, "本科一批", "物理", 650, 660.0, 670, 1000, 5)));
        assertEquals(0, countScores());
        assertEquals(0, admissionsService.search(query()).count(), "staged rows must not leak to catalog read");

        validateViaHttp(OP, id);
        approveViaHttp(REV, id);
        JsonNode outcome = publishViaHttp(PUB, id);
        assertEquals("PUBLISHED", outcome.get("state").asString());
        assertEquals(1, outcome.get("published_records").asInt());

        assertEquals(1, countScores());
        var page = admissionsService.search(query());
        assertEquals(1, page.count());
        assertEquals("集成测试大学", page.items().get(0).schoolName());
        assertEquals(650, page.items().get(0).minScore());
    }

    @Test
    void invalidFieldProducesIssuesAndCannotBeApproved() throws Exception {
        long id = createViaHttp(OP, "invalid-1", request(
                row(1L, 10L, "示例省", 2025, "本科一批", "物理", 1100, 1110.0, 1200, 1000, 5)));
        JsonNode validated = validateViaHttp(OP, id).get("batch");
        assertEquals("VALIDATION_FAILED", validated.get("state").asString());
        assertEquals(1, validated.get("invalid_count").asInt());

        HttpResponse<String> detail = request("GET", BASE + "/" + id, VIEW, null, null);
        assertEquals(200, detail.statusCode());
        JsonNode issue = objectMapper.readTree(detail.body())
                .get("records").get(0).get("issues").get(0);
        assertEquals("INVALID_SCORE_RANGE", issue.get("code").asString());

        assertEquals(409, request("POST", BASE + "/" + id + "/approve", REV, null, null).statusCode());
        assertEquals(0, countScores());
    }

    @Test
    void draftAndValidationFailedBatchesCanBeRejected() throws Exception {
        long draft = createViaHttp(OP, "reject-draft", request(
                row(1L, 10L, "示例省", 2025, "本科一批", "物理", 650, 660.0, 670, 1000, 5)));
        HttpResponse<String> draftRejected = request(
                "POST", BASE + "/" + draft + "/reject", REV, null, "{\"reason\":\"abandoned\"}");
        assertEquals(200, draftRejected.statusCode(), draftRejected.body());
        assertEquals("REJECTED", batchState(draft));
        assertEquals(409, request("POST", BASE + "/" + draft + "/validate", OP, null, null).statusCode());

        long failed = createViaHttp(OP, "reject-invalid", request(
                row(1L, 10L, "示例省", 2025, "本科一批", "物理", 1100, 1110.0, 1200, 1000, 5)));
        assertEquals("VALIDATION_FAILED", validateViaHttp(OP, failed).get("batch").get("state").asString());
        HttpResponse<String> failedRejected = request(
                "POST", BASE + "/" + failed + "/reject", REV, null, "{\"reason\":\"invalid\"}");
        assertEquals(200, failedRejected.statusCode(), failedRejected.body());
        assertEquals("REJECTED", batchState(failed));
        assertEquals(409, request("POST", BASE + "/" + failed + "/reject", REV, null, "{}").statusCode());
        assertEquals(0, countScores());
    }

    @Test
    void republishingPublishedBatchReplaysOutcomeReadOnly() throws Exception {
        long id = createViaHttp(OP, "publish-replay", request(
                row(1L, 10L, "示例省", 2025, "本科一批", "物理", 650, 660.0, 670, 1000, 5)));
        validateViaHttp(OP, id);
        approveViaHttp(REV, id);
        JsonNode first = publishViaHttp(PUB, id, "publish-replay-request");
        JsonNode replay = publishViaHttp(PUB, id, "publish-replay-request");

        assertEquals("PUBLISHED", replay.get("state").asString());
        assertEquals(first.get("published_records").asInt(), replay.get("published_records").asInt());
        assertEquals(first.get("inserted_count").asInt(), replay.get("inserted_count").asInt());
        assertEquals(first.get("updated_count").asInt(), replay.get("updated_count").asInt());
        assertEquals(1, count("SELECT COUNT(*) FROM admission_publish_log WHERE batch_id = " + id));
        assertEquals(1, count("SELECT COUNT(*) FROM operation_audit_logs"
                + " WHERE action = 'admission_import.publish' AND resource_id = '" + id + "'"));
        assertEquals(1, countScores());
        assertEquals(409, request("POST", BASE + "/" + id + "/publish", PUB, null, null, "different-request")
                .statusCode());
    }

    @Test
    void duplicateBusinessKeyWithinBatchIsRejected() throws Exception {
        ImportRecordInput duplicated = row(
                1L, 10L, "示例省", 2025, "本科一批", "物理", 650, 660.0, 670, 1000, 5);
        long id = createViaHttp(OP, "dup-1", request(duplicated, duplicated));
        JsonNode batch = validateViaHttp(OP, id).get("batch");
        assertEquals("VALIDATION_FAILED", batch.get("state").asString());
        assertEquals(2, batch.get("invalid_count").asInt());
        assertEquals(409, request("POST", BASE + "/" + id + "/approve", REV, null, null).statusCode());
        assertEquals(0, countScores());
    }

    @Test
    void sameIdempotencyRequestHasNoDuplicateSideEffects() throws Exception {
        CreateImportBatchRequest body = request(
                row(1L, 10L, "示例省", 2025, "本科一批", "物理", 650, 660.0, 670, 1000, 5));
        long first = createViaHttp(OP, "idem-same", body);
        long second = createViaHttp(OP, "idem-same", body);
        assertEquals(first, second);
        assertEquals(1, count("SELECT COUNT(*) FROM admission_import_batches"));
        assertEquals(1, count("SELECT COUNT(*) FROM admission_import_records"));
        assertEquals(1, count("SELECT COUNT(*) FROM admission_import_requests"));
    }

    @Test
    void idempotencyKeyReusedWithDifferentBodyReturns409() throws Exception {
        createViaHttp(OP, "idem-conflict", request(
                row(1L, 10L, "示例省", 2025, "本科一批", "物理", 650, 660.0, 670, 1000, 5)));
        String different = objectMapper.writeValueAsString(request(
                row(1L, 10L, "示例省", 2025, "本科一批", "物理", 600, 610.0, 620, 2000, 5)));
        HttpResponse<String> conflict = request("POST", BASE, OP, "idem-conflict", different);
        assertEquals(409, conflict.statusCode());
        assertEquals("IDEMPOTENCY_CONFLICT",
                objectMapper.readTree(conflict.body()).get("code").asString());
        assertEquals(1, count("SELECT COUNT(*) FROM admission_import_batches"));
    }

    @Test
    void approveAndPublishBeforeValidateAreRejected() throws Exception {
        long id = createViaHttp(OP, "premature", request(
                row(1L, 10L, "示例省", 2025, "本科一批", "物理", 650, 660.0, 670, 1000, 5)));
        assertEquals(409, request("POST", BASE + "/" + id + "/approve", REV, null, null).statusCode());
        assertEquals(409, request("POST", BASE + "/" + id + "/publish", PUB, null, null).statusCode());
        assertEquals(0, countScores());
    }

    @Test
    void unauthenticatedGets401AndWrongRoleGets403() throws Exception {
        assertEquals(401, request("POST", BASE, null, null, "{}").statusCode());
        assertEquals(401, request("GET", BASE, null, null, null).statusCode());
        assertEquals(403, request("POST", BASE + "/1/approve", OP, null, null).statusCode());
        assertEquals(403, request("POST", BASE + "/1/publish", VIEW, null, null).statusCode());
    }

    @Test
    void roleFilterNormalizesMatrixParamsEncodedSuffixesAndTrailingPaths() throws Exception {
        long id = createViaHttp(OP, "role-normalize", request(
                row(1L, 10L, "示例省", 2025, "本科一批", "物理", 650, 660.0, 670, 1000, 5)));
        validateViaHttp(OP, id);
        approveViaHttp(REV, id);

        assertEquals(403, request("POST", BASE + "/" + id + "/publish;x=y", OP, null, null).statusCode());
        assertEquals(403, request("POST", BASE + "/" + id + "/%70ublish", OP, null, null).statusCode());
        assertEquals(403, request("POST", BASE + "/" + id + "/publish", OP, null, null).statusCode());
        assertEquals(403, request("POST", BASE + "/" + id + "/approve;x=y", OP, null, null).statusCode());
        assertEquals(403, request("POST", BASE + "/" + id + "/reject;x=y", OP, null, "{}").statusCode());

        HttpResponse<String> published =
                request("POST", BASE + "/" + id + "/publish;ok=1", PUB, null, null);
        assertEquals(200, published.statusCode(), published.body());
        assertEquals(1, countScores());
    }

    @Test
    void unknownFieldsAtImportBoundaryReturn400WithoutCreatingBatch() throws Exception {
        Map<String, Object> valid = rawRow(1L, 10L, "示例省", 2025, "本科一批", "物理", 650);
        valid.put("bogus", 1);
        HttpResponse<String> bogus = request("POST", BASE, OP, "unknown-1", rawBody(List.of(valid)));
        assertEquals(400, bogus.statusCode(), bogus.body());
        assertEquals("UNKNOWN_IMPORT_FIELD",
                objectMapper.readTree(bogus.body()).get("code").asString());

        Map<String, Object> typo = new LinkedHashMap<>();
        typo.put("schoolId", 1);
        typo.put("major_id", 10);
        typo.put("province", "示例省");
        typo.put("year", 2025);
        typo.put("batch", "本科一批");
        typo.put("subject_type", "物理");
        typo.put("min_score", 650);
        HttpResponse<String> typoed = request("POST", BASE, OP, "unknown-2", rawBody(List.of(typo)));
        assertEquals(400, typoed.statusCode(), typoed.body());
        assertEquals("UNKNOWN_IMPORT_FIELD",
                objectMapper.readTree(typoed.body()).get("code").asString());

        assertEquals(0, count("SELECT COUNT(*) FROM admission_import_batches"));
        assertEquals(0, count("SELECT COUNT(*) FROM admission_import_requests"));
    }

    @Test
    void explicitNullScoresAtImportBoundaryReturn400WithDistinctCode() throws Exception {
        Map<String, Object> nullMin = rawRow(1L, 10L, "示例省", 2025, "本科一批", "物理", 650);
        nullMin.put("min_score", null);
        HttpResponse<String> minResponse = request("POST", BASE, OP, "null-min", rawBody(List.of(nullMin)));
        assertEquals(400, minResponse.statusCode(), minResponse.body());
        assertEquals("SCORE_EXPLICIT_NULL",
                objectMapper.readTree(minResponse.body()).get("code").asString());

        Map<String, Object> nullAvg = rawRow(1L, 10L, "示例省", 2025, "本科一批", "物理", 650);
        nullAvg.put("avg_score", null);
        HttpResponse<String> avgResponse = request("POST", BASE, OP, "null-avg", rawBody(List.of(nullAvg)));
        assertEquals(400, avgResponse.statusCode(), avgResponse.body());
        assertEquals("SCORE_EXPLICIT_NULL",
                objectMapper.readTree(avgResponse.body()).get("code").asString());

        assertEquals(0, count("SELECT COUNT(*) FROM admission_import_batches"));
    }

    @Test
    void missingMinScoreStagesButValidationFailsWithScoreRequired() throws Exception {
        Map<String, Object> record = rawRow(1L, 10L, "示例省", 2025, "本科一批", "物理", 650);
        record.remove("min_score");
        long id = createRawViaHttp(OP, "missing-min", rawBody(List.of(record)));

        JsonNode batch = validateViaHttp(OP, id).get("batch");
        assertEquals("VALIDATION_FAILED", batch.get("state").asString());
        JsonNode detail = objectMapper.readTree(request("GET", BASE + "/" + id, VIEW, null, null).body());
        assertEquals("SCORE_REQUIRED",
                detail.get("records").get(0).get("issues").get(0).get("code").asString());
        assertEquals(409, request("POST", BASE + "/" + id + "/approve", REV, null, null).statusCode());
        assertEquals(0, countScores());
    }

    @Test
    void incompleteLegacyStagedRowCannotPublishOrOverwriteExistingValues() throws Exception {
        writeJdbc.getJdbcTemplate().update("""
                INSERT INTO admission_scores
                  (school_id, major_id, province, year, batch, standardized_batch, subject_type,
                   min_score, avg_score, max_score, min_rank, plan_count)
                VALUES (1, 10, '示例省', 2025, '本科一批', 'legacy-batch', '物理', 500, 510.0, 520, 5000, 1)
                """);
        long id = insertApprovedBatchWithMissingMinScore();
        int versionBefore = count("SELECT version FROM admission_import_batches WHERE id = " + id);

        CatalogException failure = assertThrows(CatalogException.class,
                () -> importService.publish(id, publisher, null));

        assertEquals("SCORE_REQUIRED", failure.code());
        assertEquals(409, failure.status().value());
        verify(writeRepository, never()).upsertAdmissionScore(any());
        assertEquals("APPROVED", batchState(id));
        assertEquals(versionBefore, count("SELECT version FROM admission_import_batches WHERE id = " + id));
        assertEquals(0, count("SELECT COUNT(*) FROM admission_publish_log WHERE batch_id = " + id));
        assertEquals(1, countScores());
        Map<String, Object> existing = writeJdbc.getJdbcTemplate().queryForMap(
                "SELECT min_score, avg_score, max_score, min_rank, plan_count, standardized_batch"
                        + " FROM admission_scores WHERE school_id = 1 AND major_id = 10");
        assertEquals(500, ((Number) existing.get("min_score")).intValue());
        assertEquals(510.0, ((Number) existing.get("avg_score")).doubleValue(), 0.001);
        assertEquals(520, ((Number) existing.get("max_score")).intValue());
        assertEquals(5000, ((Number) existing.get("min_rank")).intValue());
        assertEquals(1, ((Number) existing.get("plan_count")).intValue());
        assertEquals("legacy-batch", existing.get("standardized_batch"));
    }

    @Test
    void publishKeepsExistingOptionalColumnsWhenStagedValuesAreAbsent() throws Exception {
        writeJdbc.getJdbcTemplate().update("""
                INSERT INTO admission_scores
                  (school_id, major_id, province, year, batch, standardized_batch, subject_type,
                   min_score, avg_score, max_score, min_rank, plan_count)
                VALUES (1, 10, '示例省', 2025, '本科一批', 'legacy-batch', '物理', 500, 510.0, 520, 5000, 1)
                """);

        Map<String, Object> record = rawRow(1L, 10L, "示例省", 2025, "本科一批", "物理", 650);
        record.remove("avg_score");
        record.remove("max_score");
        record.remove("min_rank");
        record.remove("plan_count");
        record.remove("standardized_batch");
        long id = createRawViaHttp(OP, "null-safe-upsert", rawBody(List.of(record)));
        validateViaHttp(OP, id);
        approveViaHttp(REV, id);
        publishViaHttp(PUB, id);

        assertEquals(1, countScores());
        Map<String, Object> existing = writeJdbc.getJdbcTemplate().queryForMap(
                "SELECT min_score, avg_score, max_score, min_rank, plan_count, standardized_batch"
                        + " FROM admission_scores WHERE school_id = 1 AND major_id = 10");
        assertEquals(650, ((Number) existing.get("min_score")).intValue());
        assertEquals(510.0, ((Number) existing.get("avg_score")).doubleValue(), 0.001);
        assertEquals(520, ((Number) existing.get("max_score")).intValue());
        assertEquals(5000, ((Number) existing.get("min_rank")).intValue());
        assertEquals(1, ((Number) existing.get("plan_count")).intValue());
        assertEquals("legacy-batch", existing.get("standardized_batch"));
    }

    @Test
    void concurrentApproveHasExactlyOneWinner() throws Exception {
        long id = createViaHttp(OP, "race-approve", request(
                row(1L, 10L, "示例省", 2025, "本科一批", "物理", 650, 660.0, 670, 1000, 5)));
        validateViaHttp(OP, id);

        List<String> results = race(
                () -> importService.approve(id, reviewer, null),
                () -> importService.approve(id, reviewer, null));
        assertEquals(1, results.stream().filter("OK"::equals).count(), "only one approve may win: " + results);
        assertEquals(1, count("SELECT COUNT(*) FROM operation_audit_logs WHERE action = 'admission_import.approve'"));
        assertEquals("APPROVED", batchState(id));
    }

    @Test
    void concurrentPublishDoesNotDoublePublish() throws Exception {
        long id = createViaHttp(OP, "race-publish", request(
                row(1L, 10L, "示例省", 2025, "本科一批", "物理", 650, 660.0, 670, 1000, 5)));
        validateViaHttp(OP, id);
        approveViaHttp(REV, id);

        List<String> results = race(
                () -> importService.publish(id, publisher, null),
                () -> importService.publish(id, publisher, null));
        assertEquals(1, results.stream().filter("OK"::equals).count(), "only one publish may win: " + results);
        assertEquals(1, count("SELECT COUNT(*) FROM admission_publish_log"));
        assertEquals(1, countScores());
        assertEquals("PUBLISHED", batchState(id));
    }

    /**
     * Two different approved batches publish the same *new* business key at the
     * same time. The database unique key must arbitrate a single insert; the
     * other publisher must be an update. The reported counters, the publish
     * logs and the rows actually written must all agree.
     *
     * <p>To make the race deterministic rather than timing-dependent, both
     * publisher threads are aligned on a barrier at the entry of the repository's
     * upsert, so neither can insert until both have finished any pre-flight work
     * and are ready to write the same new key at the same moment. With the old
     * pre-flight {@code SELECT} both publishers would classify the row as "not
     * present" and report two inserts for one row; with the atomic
     * insert-then-update the loser is a genuine update.
     */
    @Test
    void concurrentPublishOfSameNewBusinessKeyWritesOneRowWithHonestCounts() throws Exception {
        // Identical business values: the losing publisher's row is an unchanged
        // update, which is exactly the case Connector/J's found-rows mode reports
        // as affected=1 and the old pre-flight code misclassified as an insert.
        long batchA = createApprovedBatchWithKey("concurrent-new-key-a", 600);
        long batchB = createApprovedBatchWithKey("concurrent-new-key-b", 600);

        CyclicBarrier bothReadyToWrite = new CyclicBarrier(2);
        doAnswer(invocation -> {
            bothReadyToWrite.await(30, TimeUnit.SECONDS);
            return invocation.callRealMethod();
        }).when(writeRepository).upsertAdmissionScore(any());

        int inserted;
        int updated;
        ExecutorService pool = Executors.newFixedThreadPool(2);
        CountDownLatch go = new CountDownLatch(1);
        try {
            Future<String> a = pool.submit(() -> runAfter(go, () -> importService.publish(batchA, publisher, null)));
            Future<String> b = pool.submit(() -> runAfter(go, () -> importService.publish(batchB, publisher, null)));
            go.countDown();
            assertEquals("OK", a.get(30, TimeUnit.SECONDS), "publisher A must commit");
            assertEquals("OK", b.get(30, TimeUnit.SECONDS), "publisher B must commit");
        } finally {
            pool.shutdownNow();
            pool.awaitTermination(Duration.ofSeconds(5).toMillis(), TimeUnit.MILLISECONDS);
        }

        assertEquals(1, countScores(), "exactly one business row for the shared new key");
        assertEquals(1, count("SELECT COUNT(*) FROM admission_scores"
                + " WHERE school_id = 1 AND major_id = 10 AND province = '并发省'"));
        List<Map<String, Object>> logs = writeJdbc.getJdbcTemplate().queryForList(
                "SELECT batch_id, inserted_count, updated_count FROM admission_publish_log"
                        + " WHERE batch_id IN (" + batchA + "," + batchB + ") ORDER BY batch_id");
        assertEquals(2, logs.size(), "both batches write a publish log");
        int sumInserted = 0;
        int sumUpdated = 0;
        for (Map<String, Object> log : logs) {
            int rowInserted = ((Number) log.get("inserted_count")).intValue();
            int rowUpdated = ((Number) log.get("updated_count")).intValue();
            assertEquals(1, rowInserted + rowUpdated, "each publish log accounts for its single row");
            sumInserted += rowInserted;
            sumUpdated += rowUpdated;
        }
        inserted = sumInserted;
        updated = sumUpdated;
        assertEquals(1, inserted, "one publisher inserted the new business row");
        assertEquals(1, updated, "the other publisher updated it");
        assertEquals(countScores(), inserted, "reported inserts match rows newly written");
        assertEquals("PUBLISHED", batchState(batchA));
        assertEquals("PUBLISHED", batchState(batchB));
        assertEquals(2, count("SELECT COUNT(*) FROM operation_audit_logs"
                + " WHERE action = 'admission_import.publish'"
                + " AND resource_id IN ('" + batchA + "','" + batchB + "')"));
    }

    @Test
    void publishFailureRollsBackEveryRowAndKeepsBatchApproved() throws Exception {
        long id = insertApprovedBatchWithValidRows();
        int versionBefore = count("SELECT version FROM admission_import_batches WHERE id = " + id);
        var jdbc = writeJdbc.getJdbcTemplate();
        jdbc.execute("""
                CREATE TRIGGER trg_test_fail_publish_log
                BEFORE INSERT ON admission_publish_log
                FOR EACH ROW SIGNAL SQLSTATE '45000'
                SET MESSAGE_TEXT = 'forced publish log failure'
                """);

        DataAccessException failure;
        try {
            failure = assertThrows(DataAccessException.class,
                    () -> importService.publish(id, publisher, null));
        } finally {
            jdbc.execute("DROP TRIGGER IF EXISTS trg_test_fail_publish_log");
        }

        assertTrue(rootMessage(failure).contains("forced publish log failure"), rootMessage(failure));
        verify(writeRepository, times(2)).upsertAdmissionScore(any());
        assertEquals("APPROVED", batchState(id), "forced failure must not commit the claim");
        assertEquals(versionBefore, count("SELECT version FROM admission_import_batches WHERE id = " + id));
        assertEquals(0, count("SELECT COUNT(*) FROM admission_publish_log WHERE batch_id = " + id));
        assertEquals(0, count("SELECT COUNT(*) FROM operation_audit_logs"
                + " WHERE action = 'admission_import.publish' AND resource_id = '" + id + "'"));
        assertEquals(0, countScores(), "every upsert must be rolled back with the failed transaction");
    }

    @Test
    void auditRowsMatchActorAndBatch() throws Exception {
        long id = createViaHttp(OP, "audit-1", request(
                row(1L, 10L, "示例省", 2025, "本科一批", "物理", 650, 660.0, 670, 1000, 5)));
        validateViaHttp(OP, id);
        approveViaHttp(REV, id);
        publishViaHttp(PUB, id);

        List<Map<String, Object>> rows = writeJdbc.queryForList(
                "SELECT actor, role, action FROM operation_audit_logs"
                        + " WHERE resource_type = 'admission_import_batch' AND resource_id = :id ORDER BY id",
                Map.of("id", Long.toString(id)));
        assertEquals(List.of(
                        "admission_import.create", "admission_import.validate",
                        "admission_import.approve", "admission_import.publish"),
                rows.stream().map(r -> (String) r.get("action")).toList());
        assertEquals(List.of("olga", "olga", "rita", "paul"),
                rows.stream().map(r -> (String) r.get("actor")).toList());
    }

    @Test
    void publishUpsertsExistingBusinessKeyInsteadOfDuplicating() throws Exception {
        writeJdbc.getJdbcTemplate().update("""
                INSERT INTO admission_scores
                  (school_id, major_id, province, year, batch, subject_type, min_score, avg_score,
                   max_score, min_rank, plan_count)
                VALUES (1, 10, '示例省', 2025, '本科一批', '物理', 500, 510.0, 520, 5000, 1)
                """);
        assertEquals(1, countScores());

        long id = createViaHttp(OP, "upsert-1", request(
                row(1L, 10L, "示例省", 2025, "本科一批", "物理", 650, 660.0, 670, 1000, 5)));
        validateViaHttp(OP, id);
        approveViaHttp(REV, id);
        JsonNode outcome = publishViaHttp(PUB, id);

        assertEquals(1, countScores());
        assertEquals(650, count("SELECT min_score FROM admission_scores WHERE school_id = 1 AND major_id = 10"));
        assertEquals(0, outcome.get("inserted_count").asInt(), "existing business key is an update");
        assertEquals(1, outcome.get("updated_count").asInt());
    }

    @Test
    void publishCountsNewThenChangedBusinessKeyDeterministically() throws Exception {
        long first = createViaHttp(OP, "count-new-1", request(
                row(1L, 10L, "示例省", 2025, "本科一批", "物理", 600, 610.0, 620, 5000, 5)));
        validateViaHttp(OP, first);
        approveViaHttp(REV, first);
        JsonNode inserted = publishViaHttp(PUB, first);
        assertEquals(1, inserted.get("inserted_count").asInt());
        assertEquals(0, inserted.get("updated_count").asInt());

        long second = createViaHttp(OP, "count-new-2", request(
                row(1L, 10L, "示例省", 2025, "本科一批", "物理", 650, 660.0, 670, 1000, 5)));
        validateViaHttp(OP, second);
        approveViaHttp(REV, second);
        JsonNode updated = publishViaHttp(PUB, second);
        assertEquals(0, updated.get("inserted_count").asInt(), "existing business key is an update");
        assertEquals(1, updated.get("updated_count").asInt());
        assertEquals(1, countScores());
    }

    @Test
    void publishUpsertsSchoolLevelBusinessKeyInsteadOfDuplicating() throws Exception {
        // School-level rows have major_id NULL. The legacy unique key does not
        // dedupe them (MySQL treats NULLs as distinct), so republishing must be
        // caught by the functional unique index added in 20261206_0013.
        writeJdbc.getJdbcTemplate().update("""
                INSERT INTO admission_scores
                  (school_id, major_id, province, year, batch, subject_type, min_score, avg_score,
                   max_score, min_rank, plan_count)
                VALUES (1, NULL, '示例省', 2025, '本科一批', '物理', 500, 510.0, 520, 5000, 1)
                """);
        assertEquals(1, countScores());

        long id = createViaHttp(OP, "upsert-null-major-1", request(
                row(1L, null, "示例省", 2025, "本科一批", "物理", 650, 660.0, 670, 1000, 5)));
        validateViaHttp(OP, id);
        approveViaHttp(REV, id);
        JsonNode outcome = publishViaHttp(PUB, id);

        assertEquals(1, countScores(), "school-level republish must not insert a duplicate");
        assertEquals(650, count(
                "SELECT min_score FROM admission_scores WHERE school_id = 1 AND major_id IS NULL"));
        assertEquals(0, outcome.get("inserted_count").asInt());
        assertEquals(1, outcome.get("updated_count").asInt());
    }

    @Test
    void revalidateAfterValidationFailureUsesLegalRetryEdge() throws Exception {
        long id = createViaHttp(OP, "retry-1", request(
                row(1L, 10L, "示例省", 2025, "本科一批", "物理", 1100, 1110.0, 1200, 1000, 5)));
        assertEquals("VALIDATION_FAILED", validateViaHttp(OP, id).get("batch").get("state").asString());
        assertEquals("VALIDATION_FAILED", validateViaHttp(OP, id).get("batch").get("state").asString());
        assertEquals(2, count("SELECT COUNT(*) FROM operation_audit_logs WHERE action = 'admission_import.validate'"));
    }

    @Test
    void viewerCanListAndGetButCannotMutate() throws Exception {
        long id = createViaHttp(OP, "view-1", request(
                row(1L, 10L, "示例省", 2025, "本科一批", "物理", 650, 660.0, 670, 1000, 5)));
        HttpResponse<String> list = request("GET", BASE, VIEW, null, null);
        assertEquals(200, list.statusCode());
        assertTrue(objectMapper.readTree(list.body()).size() >= 1);
        assertEquals(200, request("GET", BASE + "/" + id, VIEW, null, null).statusCode());
        assertEquals(403, request("POST", BASE + "/" + id + "/validate", VIEW, null, null).statusCode());
    }

    @Test
    void restartConsistencyNewReaderSeesPublishedRow() throws Exception {
        long id = createViaHttp(OP, "restart-1", request(
                row(1L, 10L, "示例省", 2025, "本科一批", "物理", 650, 660.0, 670, 1000, 5)));
        validateViaHttp(OP, id);
        approveViaHttp(REV, id);
        publishViaHttp(PUB, id);

        // A brand new reader over the same pool, as a restarted process would use.
        var freshRead = new AdmissionsService(
                new AdmissionsRepository(new NamedParameterJdbcTemplate(readDataSource)));
        var page = freshRead.search(query());
        assertEquals(1, page.count());
        assertEquals(650, page.items().get(0).minScore());
    }

    // ------------------------------------------------------------------ helpers

    private ImportRecordInput row(
            Long schoolId, Long majorId, String province, Integer year, String batch, String subject,
            Integer minScore, Double avgScore, Integer maxScore, Integer minRank, Integer planCount) {
        return new ImportRecordInput(
                schoolId, majorId, province, year, batch, subject, minScore, avgScore, maxScore, minRank,
                planCount, null);
    }

    private CreateImportBatchRequest request(ImportRecordInput... rows) {
        return new CreateImportBatchRequest("IT batch", "integration", List.of(rows));
    }

    private Map<String, Object> rawRow(
            Long schoolId, Long majorId, String province, int year, String batch, String subject,
            int minScore) {
        Map<String, Object> record = new LinkedHashMap<>();
        record.put("school_id", schoolId);
        record.put("major_id", majorId);
        record.put("province", province);
        record.put("year", year);
        record.put("batch", batch);
        record.put("subject_type", subject);
        record.put("min_score", minScore);
        record.put("avg_score", minScore + 10.0);
        record.put("max_score", minScore + 20);
        record.put("min_rank", 1000);
        record.put("plan_count", 5);
        record.put("standardized_batch", "本科批");
        return record;
    }

    private String rawBody(List<Map<String, Object>> records) throws Exception {
        Map<String, Object> root = new LinkedHashMap<>();
        root.put("title", "IT raw batch");
        root.put("source_note", "integration");
        root.put("records", records);
        return objectMapper.writeValueAsString(root);
    }

    private long createRawViaHttp(String token, String key, String json) throws Exception {
        HttpResponse<String> response = request("POST", BASE, token, key, json);
        assertEquals(201, response.statusCode(), response.body());
        return objectMapper.readTree(response.body()).get("batch").get("id").asLong();
    }

    private static String rootMessage(Throwable failure) {
        Throwable current = failure;
        String message = String.valueOf(failure.getMessage());
        while (current != null) {
            if (current.getMessage() != null) {
                message = current.getMessage();
            }
            current = current.getCause();
        }
        return message;
    }

    private AdmissionQuery query() {
        return AdmissionQuery.of("示例省", 2025, "物理", null, null, null, null, null, null, null, 20, null);
    }

    private long createApprovedBatchWithKey(String idempotencyKey, int minScore) throws Exception {
        long id = createViaHttp(OP, idempotencyKey, request(
                row(1L, 10L, "并发省", 2025, "本科一批", "物理", minScore, minScore + 10.0, minScore + 20, 1000, 5)));
        validateViaHttp(OP, id);
        approveViaHttp(REV, id);
        return id;
    }

    private long createViaHttp(String token, String key, CreateImportBatchRequest body) throws Exception {
        HttpResponse<String> response =
                request("POST", BASE, token, key, objectMapper.writeValueAsString(body));
        assertEquals(201, response.statusCode(), response.body());
        return objectMapper.readTree(response.body()).get("batch").get("id").asLong();
    }

    private JsonNode validateViaHttp(String token, long id) throws Exception {
        return actionJson(token, id, "validate");
    }

    private JsonNode approveViaHttp(String token, long id) throws Exception {
        return actionJson(token, id, "approve");
    }

    private JsonNode publishViaHttp(String token, long id) throws Exception {
        return actionJson(token, id, "publish");
    }

    private JsonNode publishViaHttp(String token, long id, String requestId) throws Exception {
        return actionJson(token, id, "publish", requestId);
    }

    private JsonNode actionJson(String token, long id, String action) throws Exception {
        return actionJson(token, id, action, null);
    }

    private JsonNode actionJson(String token, long id, String action, String requestId) throws Exception {
        HttpResponse<String> response = request("POST", BASE + "/" + id + "/" + action, token, null, null, requestId);
        assertEquals(200, response.statusCode(), response.body());
        return objectMapper.readTree(response.body());
    }

    private HttpResponse<String> request(
            String method, String path, String token, String idempotencyKey, String body) throws Exception {
        return request(method, path, token, idempotencyKey, body, null);
    }

    private HttpResponse<String> request(
            String method, String path, String token, String idempotencyKey, String body, String requestId)
            throws Exception {
        HttpRequest.Builder builder = HttpRequest.newBuilder(URI.create("http://127.0.0.1:" + port + path))
                .header("Content-Type", "application/json");
        if (token != null) {
            builder.header("Authorization", "Bearer " + token);
        }
        if (idempotencyKey != null) {
            builder.header("Idempotency-Key", idempotencyKey);
        }
        if (requestId != null) {
            builder.header("X-Request-Id", requestId);
        }
        if ("GET".equals(method)) {
            builder.GET();
        } else {
            builder.method(method, body == null
                    ? HttpRequest.BodyPublishers.noBody()
                    : HttpRequest.BodyPublishers.ofString(body, StandardCharsets.UTF_8));
        }
        return http.send(builder.build(), HttpResponse.BodyHandlers.ofString(StandardCharsets.UTF_8));
    }

    private int countScores() {
        return count("SELECT COUNT(*) FROM admission_scores");
    }

    private int count(String sql) {
        Integer value = writeJdbc.getJdbcTemplate().queryForObject(sql, Integer.class);
        return value == null ? 0 : value;
    }

    private String batchState(long id) {
        return writeJdbc.getJdbcTemplate().queryForObject(
                "SELECT state FROM admission_import_batches WHERE id = " + id, String.class);
    }

    private long insertApprovedBatchWithValidRows() {
        var jdbc = writeJdbc.getJdbcTemplate();
        jdbc.update("""
                INSERT INTO admission_import_batches
                  (title, source_note, state, version, record_count, valid_count, invalid_count,
                   created_by, created_at, updated_at, validated_at, validated_by, approved_at, approved_by)
                VALUES ('forced', 'forced failure', 'APPROVED', 3, 2, 2, 0,
                        'olga', NOW(), NOW(), NOW(), 'olga', NOW(), 'rita')
                """);
        Long batchId = jdbc.queryForObject(
                "SELECT MAX(id) FROM admission_import_batches", Long.class);
        assertNotNull(batchId);
        jdbc.update("""
                INSERT INTO admission_import_records
                  (batch_id, row_no, school_id, major_id, province, year, batch, subject_type,
                   min_score, avg_score, max_score, min_rank, plan_count, validation_status, created_at)
                VALUES (?, 1, 1, 10, '强制省', 2025, '本科一批', '物理', 640, 650.0, 660, 1200, 5, 'VALID', NOW())
                """, batchId);
        jdbc.update("""
                INSERT INTO admission_import_records
                  (batch_id, row_no, school_id, major_id, province, year, batch, subject_type,
                   min_score, avg_score, max_score, min_rank, plan_count, validation_status, created_at)
                VALUES (?, 2, 1, 10, '强制省', 2025, '本科二批', '物理', 630, 640.0, 650, 1500, 5, 'VALID', NOW())
                """, batchId);
        return batchId;
    }

    private long insertApprovedBatchWithMissingMinScore() {
        var jdbc = writeJdbc.getJdbcTemplate();
        jdbc.update("""
                INSERT INTO admission_import_batches
                  (title, source_note, state, version, record_count, valid_count, invalid_count,
                   created_by, created_at, updated_at, validated_at, validated_by, approved_at, approved_by)
                VALUES ('incomplete', 'legacy staged state', 'APPROVED', 3, 1, 1, 0,
                        'olga', NOW(), NOW(), NOW(), 'olga', NOW(), 'rita')
                """);
        Long batchId = jdbc.queryForObject(
                "SELECT MAX(id) FROM admission_import_batches", Long.class);
        assertNotNull(batchId);
        jdbc.update("""
                INSERT INTO admission_import_records
                  (batch_id, row_no, school_id, major_id, province, year, batch, subject_type,
                   min_score, avg_score, max_score, min_rank, plan_count, validation_status, created_at)
                VALUES (?, 1, 1, 10, '示例省', 2025, '本科一批', '物理', NULL, NULL, NULL, NULL, NULL,
                        'VALID', NOW())
                """, batchId);
        return batchId;
    }

    @FunctionalInterface
    private interface ThrowingAction {
        void run() throws Exception;
    }

    private List<String> race(ThrowingAction first, ThrowingAction second) throws Exception {
        ExecutorService pool = Executors.newFixedThreadPool(2);
        CountDownLatch go = new CountDownLatch(1);
        try {
            Future<String> a = pool.submit(() -> runAfter(go, first));
            Future<String> b = pool.submit(() -> runAfter(go, second));
            go.countDown();
            return List.of(a.get(30, TimeUnit.SECONDS), b.get(30, TimeUnit.SECONDS));
        } finally {
            pool.shutdownNow();
            pool.awaitTermination(Duration.ofSeconds(5).toMillis(), TimeUnit.MILLISECONDS);
        }
    }

    private static String runAfter(CountDownLatch go, ThrowingAction action) {
        try {
            go.await();
            action.run();
            return "OK";
        } catch (CatalogException exc) {
            return exc.code();
        } catch (Throwable exc) {
            return exc.getClass().getSimpleName();
        }
    }
}
