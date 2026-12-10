package com.xsuperplay.gaobao.catalog;

import java.sql.ResultSet;
import java.sql.SQLException;
import java.sql.Timestamp;
import java.util.Collection;
import java.util.HashMap;
import java.util.HashSet;
import java.util.List;
import java.util.Map;
import java.util.Optional;
import java.util.Set;
import org.springframework.beans.factory.annotation.Qualifier;
import org.springframework.dao.DuplicateKeyException;
import org.springframework.jdbc.core.namedparam.MapSqlParameterSource;
import org.springframework.jdbc.core.namedparam.NamedParameterJdbcTemplate;
import org.springframework.jdbc.support.GeneratedKeyHolder;
import org.springframework.jdbc.support.KeyHolder;
import org.springframework.stereotype.Repository;

/**
 * Write-side persistence for the admissions-import workflow.
 *
 * Every method here runs on the dedicated write pool; the read catalogue never
 * sees these tables. State changes are conditional UPDATEs keyed by
 * {@code (id, state, version)} so two concurrent actors cannot both win.
 */
@Repository
public class AdmissionImportWriteRepository {

    private final NamedParameterJdbcTemplate jdbc;

    public AdmissionImportWriteRepository(@Qualifier("writeJdbcTemplate") NamedParameterJdbcTemplate jdbc) {
        this.jdbc = jdbc;
    }

    public record RequestRow(long id, String idempotencyKey, String requestHash, Long batchId, String actor) {
    }

    public record BatchRow(
            long id,
            String title,
            String sourceNote,
            String state,
            int version,
            int recordCount,
            int validCount,
            int invalidCount,
            String createdBy,
            String validatedBy,
            String approvedBy,
            String rejectedBy,
            String publishedBy,
            String rejectReason,
            String createdAt,
            String updatedAt,
            String validatedAt,
            String approvedAt,
            String rejectedAt,
            String publishedAt) {
    }

    public record StagedRow(
            long id,
            int rowNo,
            Long schoolId,
            Long majorId,
            String province,
            Integer year,
            String batch,
            String standardizedBatch,
            String subjectType,
            Integer minScore,
            Double avgScore,
            Integer maxScore,
            Integer minRank,
            Integer planCount,
            String validationStatus,
            String issuesJson) {
    }

    public record PublishLogRow(int recordCount, int insertedCount, int updatedCount) {
    }

    // ---------------------------------------------------------------- requests

    /**
     * Actor-scoped idempotency lookup. The existing database constraint is
     * UNIQUE(idempotency_key) only, so a later migration should widen it to
     * (idempotency_key, actor); this query already prevents one actor from
     * replaying another actor's batch in the service layer.
     */
    public Optional<RequestRow> findRequest(String idempotencyKey, String actor) {
        List<RequestRow> rows = jdbc.query(
                "SELECT id, idempotency_key, request_hash, batch_id, actor"
                        + " FROM admission_import_requests"
                        + " WHERE idempotency_key = :key AND actor = :actor",
                new MapSqlParameterSource()
                        .addValue("key", idempotencyKey)
                        .addValue("actor", actor),
                (rs, n) -> new RequestRow(
                        rs.getLong("id"),
                        rs.getString("idempotency_key"),
                        rs.getString("request_hash"),
                        nullableLong(rs, "batch_id"),
                        rs.getString("actor")));
        return rows.stream().findFirst();
    }

    public long insertRequest(String idempotencyKey, String requestHash, String actor) {
        KeyHolder keyHolder = new GeneratedKeyHolder();
        jdbc.update(
                "INSERT INTO admission_import_requests"
                        + " (idempotency_key, request_hash, batch_id, actor, created_at)"
                        + " VALUES (:key, :hash, NULL, :actor, NOW())",
                new MapSqlParameterSource()
                        .addValue("key", idempotencyKey)
                        .addValue("hash", requestHash)
                        .addValue("actor", actor),
                keyHolder,
                new String[] {"id"});
        Number key = keyHolder.getKey();
        if (key == null) {
            throw new IllegalStateException("Could not obtain idempotency request id");
        }
        return key.longValue();
    }

    public void bindRequest(long requestId, long batchId) {
        jdbc.update(
                "UPDATE admission_import_requests SET batch_id = :batchId WHERE id = :id AND batch_id IS NULL",
                new MapSqlParameterSource().addValue("batchId", batchId).addValue("id", requestId));
    }

    // ------------------------------------------------------------------ batches

    public long insertBatch(String title, String sourceNote, String state, String actor) {
        KeyHolder keyHolder = new GeneratedKeyHolder();
        jdbc.update(
                "INSERT INTO admission_import_batches"
                        + " (title, source_note, state, version, record_count, valid_count, invalid_count,"
                        + "  created_by, created_at, updated_at)"
                        + " VALUES (:title, :sourceNote, :state, 0, 0, 0, 0, :actor, NOW(), NOW())",
                new MapSqlParameterSource()
                        .addValue("title", title)
                        .addValue("sourceNote", sourceNote)
                        .addValue("state", state)
                        .addValue("actor", actor),
                keyHolder,
                new String[] {"id"});
        Number key = keyHolder.getKey();
        if (key == null) {
            throw new IllegalStateException("Could not obtain import batch id");
        }
        return key.longValue();
    }

    public Optional<BatchRow> findBatch(long id) {
        List<BatchRow> rows = jdbc.query(
                "SELECT * FROM admission_import_batches WHERE id = :id",
                new MapSqlParameterSource("id", id),
                (rs, n) -> mapBatch(rs));
        return rows.stream().findFirst();
    }

    public List<BatchRow> listBatches(int limit) {
        return jdbc.query(
                "SELECT * FROM admission_import_batches ORDER BY id DESC LIMIT :limit",
                new MapSqlParameterSource("limit", limit),
                (rs, n) -> mapBatch(rs));
    }

    public int markValidating(long id, String expectedState, int expectedVersion) {
        return jdbc.update(
                "UPDATE admission_import_batches"
                        + " SET state = 'VALIDATING', version = version + 1, updated_at = NOW()"
                        + " WHERE id = :id AND state = :expectedState AND version = :version",
                new MapSqlParameterSource()
                        .addValue("id", id)
                        .addValue("expectedState", expectedState)
                        .addValue("version", expectedVersion));
    }

    public int finishValidation(
            long id, int expectedVersion, String newState, int recordCount, int validCount, int invalidCount,
            String actor) {
        return jdbc.update(
                "UPDATE admission_import_batches"
                        + " SET state = :newState, version = version + 1, updated_at = NOW(),"
                        + "     validated_at = NOW(), validated_by = :actor,"
                        + "     record_count = :recordCount, valid_count = :validCount, invalid_count = :invalidCount"
                        + " WHERE id = :id AND state = 'VALIDATING' AND version = :version",
                new MapSqlParameterSource()
                        .addValue("newState", newState)
                        .addValue("recordCount", recordCount)
                        .addValue("validCount", validCount)
                        .addValue("invalidCount", invalidCount)
                        .addValue("actor", actor)
                        .addValue("id", id)
                        .addValue("version", expectedVersion));
    }

    public int approve(long id, String expectedState, int expectedVersion, String actor) {
        return jdbc.update(
                "UPDATE admission_import_batches"
                        + " SET state = 'APPROVED', version = version + 1, updated_at = NOW(),"
                        + "     approved_at = NOW(), approved_by = :actor"
                        + " WHERE id = :id AND state = :expectedState AND version = :version",
                new MapSqlParameterSource()
                        .addValue("id", id)
                        .addValue("expectedState", expectedState)
                        .addValue("version", expectedVersion)
                        .addValue("actor", actor));
    }

    public int reject(long id, String expectedState, int expectedVersion, String actor, String reason) {
        return jdbc.update(
                "UPDATE admission_import_batches"
                        + " SET state = 'REJECTED', version = version + 1, updated_at = NOW(),"
                        + "     rejected_at = NOW(), rejected_by = :actor, reject_reason = :reason"
                        + " WHERE id = :id AND state = :expectedState AND version = :version",
                new MapSqlParameterSource()
                        .addValue("id", id)
                        .addValue("expectedState", expectedState)
                        .addValue("version", expectedVersion)
                        .addValue("actor", actor)
                        .addValue("reason", reason));
    }

    public int markPublished(long id, String expectedState, int expectedVersion, String actor) {
        return jdbc.update(
                "UPDATE admission_import_batches"
                        + " SET state = 'PUBLISHED', version = version + 1, updated_at = NOW(),"
                        + "     published_at = NOW(), published_by = :actor"
                        + " WHERE id = :id AND state = :expectedState AND version = :version",
                new MapSqlParameterSource()
                        .addValue("id", id)
                        .addValue("expectedState", expectedState)
                        .addValue("version", expectedVersion)
                        .addValue("actor", actor));
    }

    // ------------------------------------------------------------------ records

    public void insertRecord(long batchId, int rowNo, ImportRecordInput input) {
        jdbc.update(
                "INSERT INTO admission_import_records"
                        + " (batch_id, row_no, school_id, major_id, province, year, batch, standardized_batch,"
                        + "  subject_type, min_score, avg_score, max_score, min_rank, plan_count,"
                        + "  validation_status, issues_json, created_at)"
                        + " VALUES (:batchId, :rowNo, :schoolId, :majorId, :province, :year, :batch,"
                        + "  :standardizedBatch, :subjectType, :minScore, :avgScore, :maxScore, :minRank,"
                        + "  :planCount, 'STAGED', NULL, NOW())",
                new MapSqlParameterSource()
                        .addValue("batchId", batchId)
                        .addValue("rowNo", rowNo)
                        .addValue("schoolId", input == null ? null : input.schoolId())
                        .addValue("majorId", input == null ? null : input.majorId())
                        .addValue("province", input == null ? null : input.province())
                        .addValue("year", input == null ? null : input.year())
                        .addValue("batch", input == null ? null : input.batch())
                        .addValue("standardizedBatch", input == null ? null : input.standardizedBatch())
                        .addValue("subjectType", input == null ? null : input.subjectType())
                        .addValue("minScore", input == null ? null : input.minScore())
                        .addValue("avgScore", input == null ? null : input.avgScore())
                        .addValue("maxScore", input == null ? null : input.maxScore())
                        .addValue("minRank", input == null ? null : input.minRank())
                        .addValue("planCount", input == null ? null : input.planCount()));
    }

    public List<StagedRow> findRecords(long batchId) {
        return jdbc.query(
                "SELECT * FROM admission_import_records WHERE batch_id = :batchId ORDER BY row_no ASC",
                new MapSqlParameterSource("batchId", batchId),
                (rs, n) -> new StagedRow(
                        rs.getLong("id"),
                        rs.getInt("row_no"),
                        nullableLong(rs, "school_id"),
                        nullableLong(rs, "major_id"),
                        rs.getString("province"),
                        nullableInt(rs, "year"),
                        rs.getString("batch"),
                        rs.getString("standardized_batch"),
                        rs.getString("subject_type"),
                        nullableInt(rs, "min_score"),
                        nullableDouble(rs, "avg_score"),
                        nullableInt(rs, "max_score"),
                        nullableInt(rs, "min_rank"),
                        nullableInt(rs, "plan_count"),
                        rs.getString("validation_status"),
                        rs.getString("issues_json")));
    }

    public void updateRecordValidation(long recordId, String status, String issuesJson) {
        jdbc.update(
                "UPDATE admission_import_records SET validation_status = :status, issues_json = :issues"
                        + " WHERE id = :id",
                new MapSqlParameterSource()
                        .addValue("status", status)
                        .addValue("issues", issuesJson)
                        .addValue("id", recordId));
    }

    // ------------------------------------------------------------- reference ids

    public Set<Long> existingSchoolIds(Collection<Long> ids) {
        return existingIds("schools", ids);
    }

    public Set<Long> existingMajorIds(Collection<Long> ids) {
        return existingIds("majors", ids);
    }

    private Set<Long> existingIds(String table, Collection<Long> ids) {
        if (ids == null || ids.isEmpty()) {
            return Set.of();
        }
        return new HashSet<>(jdbc.queryForList(
                "SELECT id FROM " + table + " WHERE id IN (:ids)",
                new MapSqlParameterSource("ids", ids),
                Long.class));
    }

    // ------------------------------------------------------------------- publish

    /**
     * MySQL upsert used inside the publish transaction. The return value is the
     * JDBC affected-row count (1 = inserted, 2 = changed, 0 = unchanged).
     */
    private static MapSqlParameterSource scoreArgs(StagedRow row) {
        return new MapSqlParameterSource()
                .addValue("schoolId", row.schoolId())
                .addValue("majorId", row.majorId())
                .addValue("province", row.province())
                .addValue("year", row.year())
                .addValue("batch", row.batch())
                .addValue("standardizedBatch", row.standardizedBatch())
                .addValue("subjectType", row.subjectType())
                .addValue("minScore", row.minScore())
                .addValue("avgScore", row.avgScore())
                .addValue("maxScore", row.maxScore())
                .addValue("minRank", row.minRank())
                .addValue("planCount", row.planCount());
    }

    /** {@link #upsertAdmissionScore} result: this transaction inserted the row. */
    public static final int UPSERT_INSERTED = 1;

    /** {@link #upsertAdmissionScore} result: the unique key already existed, so the row was updated. */
    public static final int UPSERT_UPDATED = 2;

    /**
     * Publish one admission score, classifying insert-vs-update from the unique
     * key itself instead of from a pre-flight existence {@code SELECT}.
     *
     * <p>The transaction first attempts a plain {@code INSERT}. The database
     * unique key ({@code uq_admission_score_null_major} on
     * {@code (school_id, province, year, batch, subject_type, COALESCE(major_id, 0))})
     * is the only arbiter of "who inserted": the statement that succeeds inserts,
     * and any concurrent statement for the same business key blocks on the
     * uncommitted row and then fails with a duplicate-key error once the winner
     * commits. The loser is then resolved with an {@code UPDATE} that keeps the
     * legacy {@code COALESCE} semantics for optional columns.
     *
     * <p>This is race-safe: two approved batches publishing the same <em>new</em>
     * business key concurrently produce exactly one insert and one update, so the
     * returned counters match the rows actually written. The previous
     * {@code SELECT COUNT(*)} pre-flight could report "absent" to both
     * transactions and double-count a single inserted row.
     *
     * <p>The classification is also independent of the Connector/J
     * {@code useAffectedRows}/CLIENT_FOUND_ROWS mode, because it never reads the
     * ambiguous {@code INSERT ... ON DUPLICATE KEY UPDATE} affected-row count.
     *
     * @return {@link #UPSERT_INSERTED} if this call inserted the row, or
     *     {@link #UPSERT_UPDATED} if the business key already existed.
     */
    public int upsertAdmissionScore(StagedRow row) {
        MapSqlParameterSource args = scoreArgs(row);
        try {
            jdbc.update(
                    "INSERT INTO admission_scores"
                            + " (school_id, major_id, province, year, batch, standardized_batch, subject_type,"
                            + "  min_score, avg_score, max_score, min_rank, plan_count)"
                            + " VALUES (:schoolId, :majorId, :province, :year, :batch, :standardizedBatch,"
                            + "  :subjectType, :minScore, :avgScore, :maxScore, :minRank, :planCount)",
                    args);
            return UPSERT_INSERTED;
        } catch (DuplicateKeyException duplicate) {
            // Another transaction (or an earlier publish) holds this business key.
            // MySQL rolls back only the failed statement, not the transaction, so
            // the publish can continue on the same connection.
            jdbc.update(
                    "UPDATE admission_scores SET"
                            + "  standardized_batch = COALESCE(:standardizedBatch, standardized_batch),"
                            + "  min_score = :minScore,"
                            + "  avg_score = COALESCE(:avgScore, avg_score),"
                            + "  max_score = COALESCE(:maxScore, max_score),"
                            + "  min_rank = COALESCE(:minRank, min_rank),"
                            + "  plan_count = COALESCE(:planCount, plan_count)"
                            + " WHERE school_id = :schoolId AND province = :province AND year = :year"
                            + "  AND batch = :batch AND subject_type = :subjectType"
                            + "  AND COALESCE(major_id, 0) = COALESCE(:majorId, 0)",
                    args);
            return UPSERT_UPDATED;
        }
    }

    public Optional<PublishLogRow> findPublishLog(long batchId) {
        List<PublishLogRow> rows = jdbc.query(
                "SELECT record_count, inserted_count, updated_count FROM admission_publish_log"
                        + " WHERE batch_id = :batchId ORDER BY id DESC LIMIT 1",
                new MapSqlParameterSource("batchId", batchId),
                (rs, n) -> new PublishLogRow(
                        rs.getInt("record_count"),
                        rs.getInt("inserted_count"),
                        rs.getInt("updated_count")));
        return rows.stream().findFirst();
    }

    /** Request id of the committed publish, used to authenticate a read-only retry replay. */
    public Optional<String> findPublishAuditRequestId(long batchId) {
        List<String> rows = jdbc.queryForList(
                "SELECT request_id FROM operation_audit_logs"
                        + " WHERE resource_type = 'admission_import_batch' AND resource_id = :id"
                        + " AND action = 'admission_import.publish' AND outcome = 'PUBLISHED'"
                        + " ORDER BY id DESC LIMIT 1",
                new MapSqlParameterSource("id", Long.toString(batchId)),
                String.class);
        return rows.stream().findFirst();
    }

    public void insertPublishLog(
            long batchId, String actor, int recordCount, int insertedCount, int updatedCount, String detailsJson) {
        jdbc.update(
                "INSERT INTO admission_publish_log"
                        + " (batch_id, published_by, record_count, inserted_count, updated_count, details_json, created_at)"
                        + " VALUES (:batchId, :actor, :recordCount, :inserted, :updated, :details, NOW())",
                new MapSqlParameterSource()
                        .addValue("batchId", batchId)
                        .addValue("actor", actor)
                        .addValue("recordCount", recordCount)
                        .addValue("inserted", insertedCount)
                        .addValue("updated", updatedCount)
                        .addValue("details", detailsJson));
    }

    public void insertAudit(
            String requestId, String actor, String role, String action, String resourceType,
            String resourceId, String outcome, String detailJson) {
        jdbc.update(
                "INSERT INTO operation_audit_logs"
                        + " (request_id, actor, role, action, resource_type, resource_id, outcome, detail_json,"
                        + "  ip_hash, created_at)"
                        + " VALUES (:requestId, :actor, :role, :action, :resourceType, :resourceId, :outcome,"
                        + "  :detail, NULL, NOW())",
                new MapSqlParameterSource()
                        .addValue("requestId", requestId)
                        .addValue("actor", actor)
                        .addValue("role", role)
                        .addValue("action", action)
                        .addValue("resourceType", resourceType)
                        .addValue("resourceId", resourceId)
                        .addValue("outcome", outcome)
                        .addValue("detail", detailJson));
    }

    // -------------------------------------------------------------------- mapping

    private static BatchRow mapBatch(ResultSet rs) throws SQLException {
        return new BatchRow(
                rs.getLong("id"),
                rs.getString("title"),
                rs.getString("source_note"),
                rs.getString("state"),
                rs.getInt("version"),
                rs.getInt("record_count"),
                rs.getInt("valid_count"),
                rs.getInt("invalid_count"),
                rs.getString("created_by"),
                rs.getString("validated_by"),
                rs.getString("approved_by"),
                rs.getString("rejected_by"),
                rs.getString("published_by"),
                rs.getString("reject_reason"),
                timestamp(rs, "created_at"),
                timestamp(rs, "updated_at"),
                timestamp(rs, "validated_at"),
                timestamp(rs, "approved_at"),
                timestamp(rs, "rejected_at"),
                timestamp(rs, "published_at"));
    }

    private static String timestamp(ResultSet rs, String column) throws SQLException {
        Timestamp value = rs.getTimestamp(column);
        return value == null ? null : value.toInstant().toString();
    }

    private static Integer nullableInt(ResultSet rs, String column) throws SQLException {
        int value = rs.getInt(column);
        return rs.wasNull() ? null : value;
    }

    private static Long nullableLong(ResultSet rs, String column) throws SQLException {
        long value = rs.getLong(column);
        return rs.wasNull() ? null : value;
    }

    private static Double nullableDouble(ResultSet rs, String column) throws SQLException {
        double value = rs.getDouble(column);
        return rs.wasNull() ? null : value;
    }
}
