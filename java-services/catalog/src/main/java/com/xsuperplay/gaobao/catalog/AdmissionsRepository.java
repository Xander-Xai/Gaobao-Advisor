package com.xsuperplay.gaobao.catalog;

import java.sql.ResultSet;
import java.sql.SQLException;
import java.util.ArrayList;
import java.util.List;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.dao.DataAccessException;
import org.springframework.jdbc.core.namedparam.MapSqlParameterSource;
import org.springframework.jdbc.core.namedparam.NamedParameterJdbcTemplate;
import org.springframework.stereotype.Repository;

/**
 * Read-only, parameterized projection over the existing admissions tables.
 *
 * The service never owns the schema: it reads the SQLAlchemy/Alembic tables
 * through a least-privilege account. Cursor pagination uses the monotonic
 * primary key so results stay stable while rows are appended.
 */
@Repository
public class AdmissionsRepository {
    private static final Logger log = LoggerFactory.getLogger(AdmissionsRepository.class);

    private static final String SELECT = """
            SELECT a.id AS id, a.school_id AS school_id, s.name AS school_name,
                   a.major_id AS major_id, m.name AS major_name,
                   a.province AS province, a.year AS year, a.batch AS batch,
                   a.standardized_batch AS standardized_batch, a.subject_type AS subject_type,
                   a.min_score AS min_score, a.avg_score AS avg_score, a.max_score AS max_score,
                   a.min_rank AS min_rank, a.plan_count AS plan_count,
                   s.data_source_note AS data_source_note,
                   CASE WHEN s.special_type = 'SYNTHETIC_DEMO_DATA' THEN 1 ELSE 0 END AS synthetic
              FROM admission_scores a
              JOIN schools s ON s.id = a.school_id
              LEFT JOIN majors m ON m.id = a.major_id
            """;

    private final NamedParameterJdbcTemplate jdbc;

    public AdmissionsRepository(NamedParameterJdbcTemplate jdbc) {
        this.jdbc = jdbc;
    }

    public long count(AdmissionQuery query) {
        var where = buildWhere(query, false);
        Long total = jdbc.queryForObject(
                "SELECT COUNT(*) FROM admission_scores a" + where.sql(), where.args(), Long.class);
        return total == null ? 0L : total;
    }

    public List<AdmissionRecord> page(AdmissionQuery query) {
        var where = buildWhere(query, true);
        where.args().addValue("pageSize", query.limit() + 1);
        return jdbc.query(
                SELECT + where.sql() + " ORDER BY a.id ASC LIMIT :pageSize",
                where.args(),
                (rs, rowNum) -> map(rs));
    }

    public long countComparable(RankComparisonQuery query) {
        return countRankRows(query, false);
    }

    public long countMissingRank(RankComparisonQuery query) {
        return countRankRows(query, true);
    }

    private long countRankRows(RankComparisonQuery query, boolean missingRank) {
        var where = buildRankWhere(query, missingRank);
        Long total = jdbc.queryForObject(
                "SELECT COUNT(*) FROM admission_scores a" + where.sql(), where.args(), Long.class);
        return total == null ? 0L : total;
    }

    public List<AdmissionRecord> pageComparable(RankComparisonQuery query) {
        var where = buildRankWhere(query, false);
        if (query.cursor() != null) {
            where.sql().append(" AND a.id > :cursor");
            where.args().addValue("cursor", query.cursor());
        }
        where.args().addValue("pageSize", query.limit() + 1);
        return jdbc.query(
                SELECT + where.sql() + " ORDER BY a.id ASC LIMIT :pageSize",
                where.args(),
                (rs, rowNum) -> map(rs));
    }

    private Where buildRankWhere(RankComparisonQuery query, boolean missingRank) {
        var where = new Where();
        where.sql()
                .append(" WHERE a.province = :province")
                .append(" AND a.subject_type = :subjectType")
                .append(" AND a.batch = :batch")
                .append(" AND a.year BETWEEN :fromYear AND :toYear")
                .append(missingRank ? " AND a.min_rank IS NULL" : " AND a.min_rank IS NOT NULL");
        where.args().addValue("province", query.province());
        where.args().addValue("subjectType", query.subjectType());
        where.args().addValue("batch", query.batch());
        where.args().addValue("fromYear", query.fromYear());
        where.args().addValue("toYear", query.toYear());
        if (!query.schoolIds().isEmpty()) {
            where.sql().append(" AND a.school_id IN (:schoolIds)");
            where.args().addValue("schoolIds", query.schoolIds());
        }
        return where;
    }

    public long screenCount(ScreeningQuery query) {
        var where = buildScreenWhere(query, false);
        Long total = jdbc.queryForObject(
                "SELECT COUNT(*) FROM admission_scores a"
                        + " JOIN schools s ON s.id = a.school_id"
                        + where.sql(), where.args(), Long.class);
        return total == null ? 0L : total;
    }

    public long screenMissingRank(ScreeningQuery query) {
        var where = buildScreenWhere(query, false);
        where.sql().append(" AND a.min_rank IS NULL");
        Long total = jdbc.queryForObject(
                "SELECT COUNT(*) FROM admission_scores a"
                        + " JOIN schools s ON s.id = a.school_id"
                        + where.sql(), where.args(), Long.class);
        return total == null ? 0L : total;
    }

    public List<AdmissionRecord> screenPage(ScreeningQuery query) {
        var where = buildScreenWhere(query, true);
        where.args().addValue("pageSize", query.limit() + 1);
        return jdbc.query(
                SELECT + where.sql() + " ORDER BY a.id ASC LIMIT :pageSize",
                where.args(),
                (rs, rowNum) -> map(rs));
    }

    private Where buildScreenWhere(ScreeningQuery query, boolean includeCursor) {
        var where = new Where();
        where.sql()
                .append(" WHERE a.province = :province")
                .append(" AND a.subject_type = :subjectType");
        where.args().addValue("province", query.province());
        where.args().addValue("subjectType", query.subjectType());
        if (query.fromYear() != null) {
            where.sql().append(" AND a.year >= :fromYear");
            where.args().addValue("fromYear", query.fromYear());
        }
        if (query.toYear() != null) {
            where.sql().append(" AND a.year <= :toYear");
            where.args().addValue("toYear", query.toYear());
        }
        if (query.schoolId() != null) {
            where.sql().append(" AND a.school_id = :schoolId");
            where.args().addValue("schoolId", query.schoolId());
        }
        if (query.majorId() != null) {
            where.sql().append(" AND a.major_id = :majorId");
            where.args().addValue("majorId", query.majorId());
        }
        if (query.batch() != null) {
            where.sql().append(" AND a.batch = :batch");
            where.args().addValue("batch", query.batch());
        }
        if (query.minScoreGte() != null) {
            where.sql().append(" AND a.min_score >= :minScoreGte");
            where.args().addValue("minScoreGte", query.minScoreGte());
        }
        if (query.minScoreLte() != null) {
            where.sql().append(" AND a.min_score <= :minScoreLte");
            where.args().addValue("minScoreLte", query.minScoreLte());
        }
        if (query.minRankGte() != null) {
            where.sql().append(" AND a.min_rank >= :minRankGte");
            where.args().addValue("minRankGte", query.minRankGte());
        }
        if (query.minRankLte() != null) {
            where.sql().append(" AND a.min_rank <= :minRankLte");
            where.args().addValue("minRankLte", query.minRankLte());
        }
        if (query.level() != null) {
            where.sql().append(" AND s.level = :level");
            where.args().addValue("level", query.level());
        }
        if (query.schoolType() != null) {
            where.sql().append(" AND s.school_type = :schoolType");
            where.args().addValue("schoolType", query.schoolType());
        }
        if (includeCursor && query.cursor() != null) {
            where.sql().append(" AND a.id > :cursor");
            where.args().addValue("cursor", query.cursor());
        }
        return where;
    }

    public CatalogMeta meta() {
        var snapshot = latestSnapshot();
        List<Integer> years = jdbc.queryForList(
                "SELECT DISTINCT year FROM admission_scores WHERE year IS NOT NULL ORDER BY year DESC LIMIT 50",
                new MapSqlParameterSource(),
                Integer.class);
        List<String> provinces = jdbc.queryForList(
                "SELECT DISTINCT province FROM admission_scores WHERE province IS NOT NULL ORDER BY province LIMIT 64",
                new MapSqlParameterSource(),
                String.class);
        List<String> subjectTypes = jdbc.queryForList(
                "SELECT DISTINCT subject_type FROM admission_scores WHERE subject_type IS NOT NULL"
                        + " ORDER BY subject_type LIMIT 32",
                new MapSqlParameterSource(),
                String.class);
        return new CatalogMeta(
                snapshot.profile(),
                snapshot.datasetVersion(),
                snapshot.synthetic(),
                snapshot.sourceNote(),
                snapshot.generatedAt(),
                years,
                provinces,
                subjectTypes);
    }

    public long countMajors(String q, String category) {
        var where = buildMajorWhere(q, category);
        Long total = jdbc.queryForObject("SELECT COUNT(*) FROM majors m" + where.sql(), where.args(), Long.class);
        return total == null ? 0L : total;
    }

    public List<MajorSummary> pageMajors(String q, String category, int limit, Long cursor) {
        var where = buildMajorWhere(q, category);
        if (cursor != null) {
            where.sql().append(" AND m.id > :cursor");
            where.args().addValue("cursor", cursor);
        }
        where.args().addValue("pageSize", limit + 1);
        return jdbc.query(
                "SELECT m.id, m.name, m.category, m.sub_category, m.education_level, m.is_hot FROM majors m"
                        + where.sql() + " ORDER BY m.id ASC LIMIT :pageSize",
                where.args(),
                (rs, rowNum) -> new MajorSummary(
                        rs.getLong("id"),
                        rs.getString("name"),
                        rs.getString("category"),
                        rs.getString("sub_category"),
                        rs.getString("education_level"),
                        rs.getInt("is_hot") != 0));
    }

    private Where buildMajorWhere(String q, String category) {
        var where = new Where();
        where.sql().append(" WHERE 1=1");
        if (q != null) {
            where.sql().append(" AND LOCATE(:q, m.name) > 0");
            where.args().addValue("q", q);
        }
        if (category != null) {
            where.sql().append(" AND m.category = :category");
            where.args().addValue("category", category);
        }
        return where;
    }

    private Where buildWhere(AdmissionQuery query, boolean includeCursor) {
        var where = new Where();
        where.sql().append(" WHERE 1=1");
        if (query.province() != null) {
            where.sql().append(" AND a.province = :province");
            where.args().addValue("province", query.province());
        }
        if (query.year() != null) {
            where.sql().append(" AND a.year = :year");
            where.args().addValue("year", query.year());
        }
        if (query.subjectType() != null) {
            where.sql().append(" AND a.subject_type = :subjectType");
            where.args().addValue("subjectType", query.subjectType());
        }
        if (query.schoolId() != null) {
            where.sql().append(" AND a.school_id = :schoolId");
            where.args().addValue("schoolId", query.schoolId());
        }
        if (query.majorId() != null) {
            where.sql().append(" AND a.major_id = :majorId");
            where.args().addValue("majorId", query.majorId());
        }
        if (query.batch() != null) {
            where.sql().append(" AND a.batch = :batch");
            where.args().addValue("batch", query.batch());
        }
        if (query.minScoreGte() != null) {
            where.sql().append(" AND a.min_score >= :minScoreGte");
            where.args().addValue("minScoreGte", query.minScoreGte());
        }
        if (query.minScoreLte() != null) {
            where.sql().append(" AND a.min_score <= :minScoreLte");
            where.args().addValue("minScoreLte", query.minScoreLte());
        }
        if (query.minRankGte() != null) {
            where.sql().append(" AND a.min_rank >= :minRankGte");
            where.args().addValue("minRankGte", query.minRankGte());
        }
        if (query.minRankLte() != null) {
            where.sql().append(" AND a.min_rank <= :minRankLte");
            where.args().addValue("minRankLte", query.minRankLte());
        }
        if (includeCursor && query.cursor() != null) {
            where.sql().append(" AND a.id > :cursor");
            where.args().addValue("cursor", query.cursor());
        }
        return where;
    }

    private Snapshot latestSnapshot() {
        try {
            List<Snapshot> rows = jdbc.query(
                    "SELECT profile, dataset_version, is_synthetic, source_note, generated_at"
                            + " FROM dataset_snapshots ORDER BY id DESC LIMIT 1",
                    new MapSqlParameterSource(),
                    (rs, rowNum) -> new Snapshot(
                            rs.getString("profile"),
                            rs.getString("dataset_version"),
                            rs.getInt("is_synthetic") != 0,
                            rs.getString("source_note"),
                            rs.getTimestamp("generated_at") == null
                                    ? null
                                    : rs.getTimestamp("generated_at").toInstant().toString()));
            return rows.isEmpty() ? Snapshot.EMPTY : rows.get(0);
        } catch (DataAccessException exc) {
            // An imported dataset may predate the provenance table. Report
            // "unregistered" instead of failing the whole catalogue.
            log.warn("Dataset snapshot metadata is unavailable ({})", exc.getClass().getSimpleName());
            return Snapshot.EMPTY;
        }
    }

    private static AdmissionRecord map(ResultSet rs) throws SQLException {
        return new AdmissionRecord(
                rs.getLong("id"),
                rs.getLong("school_id"),
                rs.getString("school_name"),
                nullableLong(rs, "major_id"),
                rs.getString("major_name"),
                rs.getString("province"),
                rs.getInt("year"),
                rs.getString("batch"),
                rs.getString("standardized_batch"),
                rs.getString("subject_type"),
                nullableInt(rs, "min_score"),
                nullableDouble(rs, "avg_score"),
                nullableInt(rs, "max_score"),
                nullableInt(rs, "min_rank"),
                nullableInt(rs, "plan_count"),
                rs.getString("data_source_note"),
                rs.getInt("synthetic") != 0);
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

    private record Snapshot(String profile, String datasetVersion, boolean synthetic, String sourceNote, String generatedAt) {
        static final Snapshot EMPTY = new Snapshot(null, null, false, null, null);
    }

    private static final class Where {
        private final StringBuilder sql = new StringBuilder();
        private final MapSqlParameterSource args = new MapSqlParameterSource();

        StringBuilder sql() {
            return sql;
        }

        MapSqlParameterSource args() {
            return args;
        }
    }
}
