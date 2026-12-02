package com.xsuperplay.gaobao.catalog;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertThrows;
import static org.junit.jupiter.api.Assertions.assertTrue;

import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.jdbc.core.namedparam.NamedParameterJdbcTemplate;
import org.springframework.jdbc.datasource.DriverManagerDataSource;

/** Cross-year rank comparison over the same province and subject type. */
class RankComparisonTest {
    private AdmissionsService service;

    @BeforeEach
    void setUp() {
        var ds = new DriverManagerDataSource(
                "jdbc:h2:mem:gaobao_rank_cmp;MODE=MySQL;DB_CLOSE_DELAY=-1;NON_KEYWORDS=YEAR", "sa", "");
        var jdbc = new JdbcTemplate(ds);
        jdbc.execute("DROP TABLE IF EXISTS admission_scores");
        jdbc.execute("DROP TABLE IF EXISTS majors");
        jdbc.execute("DROP TABLE IF EXISTS schools");
        jdbc.execute("""
                CREATE TABLE schools (
                    id BIGINT PRIMARY KEY, name VARCHAR(100), province VARCHAR(20), city VARCHAR(30),
                    level VARCHAR(20), school_type VARCHAR(20), ranking INT,
                    is_985 INT, is_211 INT, is_double_first_class INT,
                    special_type VARCHAR(50), data_source_note VARCHAR(200)
                )
                """);
        jdbc.execute("""
                CREATE TABLE majors (
                    id BIGINT PRIMARY KEY, name VARCHAR(100), category VARCHAR(50),
                    sub_category VARCHAR(50), education_level VARCHAR(10), is_hot INT
                )
                """);
        jdbc.execute("""
                CREATE TABLE admission_scores (
                    id BIGINT PRIMARY KEY, school_id BIGINT, major_id BIGINT,
                    province VARCHAR(20), year INT, batch VARCHAR(20), standardized_batch VARCHAR(20),
                    subject_type VARCHAR(10), min_score INT, avg_score DOUBLE, max_score INT,
                    min_rank INT, plan_count INT
                )
                """);
        jdbc.update("""
                INSERT INTO schools VALUES
                (1,'甲校','示例省','甲城','普通','综合',NULL,0,0,0,'SYNTHETIC_DEMO_DATA','合成'),
                (2,'乙校','示例省','乙城','普通','理工',NULL,0,0,0,'SYNTHETIC_DEMO_DATA','合成')
                """);
        jdbc.update("INSERT INTO majors VALUES (10,'计算机科学与技术','工学','计算机类','本科',1)");
        jdbc.update("""
                INSERT INTO admission_scores VALUES
                (1,1,10,'示例省',2023,'本科一批',NULL,'物理',600,NULL,NULL,1000,5),
                (2,1,10,'示例省',2024,'本科一批',NULL,'物理',610,NULL,NULL,900,5),
                (3,1,10,'示例省',2025,'本科一批',NULL,'物理',620,NULL,NULL,NULL,5),
                (4,2,10,'示例省',2023,'本科一批',NULL,'物理',590,NULL,NULL,1500,4),
                (5,2,10,'示例省',2025,'本科一批',NULL,'物理',630,NULL,NULL,800,4),
                (6,1,10,'示例省',2025,'本科一批',NULL,'历史',600,NULL,NULL,500,5),
                (7,1,10,'其他省',2024,'本科一批',NULL,'物理',600,NULL,NULL,700,5),
                (8,1,10,'示例省',2024,'提前批',NULL,'物理',600,NULL,NULL,700,5)
                """);
        service = new AdmissionsService(new AdmissionsRepository(new NamedParameterJdbcTemplate(ds)));
    }

    private RankComparisonQuery query(String schoolIds, int limit, String cursor) {
        return RankComparisonQuery.of("示例省", "物理", "本科一批", 2023, 2025, schoolIds, limit, cursor);
    }

    @Test
    void comparisonUsesSameProvinceSubjectAndBoundedYears() {
        var page = service.rankComparison(query(null, 20, null));
        assertEquals(4L, page.total());
        assertEquals(4, page.count());
        assertEquals(1L, page.missingRankCount());
        assertEquals("DESCRIPTIVE_ONLY_SAME_PROVINCE_SUBJECT_BATCH", page.comparability());
        assertEquals(3, page.query().spanYears());
        assertTrue(page.items().stream().allMatch(r -> r.minRank() != null));
        assertTrue(page.items().stream().allMatch(r -> r.province().equals("示例省")));
        assertTrue(page.items().stream().allMatch(r -> r.subjectType().equals("物理")));
        assertTrue(page.items().stream().allMatch(r -> r.batch().equals("本科一批")));
        assertTrue(page.items().stream().allMatch(r -> r.year() >= 2023 && r.year() <= 2025));
    }

    @Test
    void missingRankIsCountedNotFabricated() {
        var page = service.rankComparison(query("1", 20, null));
        assertEquals(2, page.count());
        assertEquals(1L, page.missingRankCount());
    }

    @Test
    void cursorStepsByStableIdWithoutChangingTotal() {
        var first = service.rankComparison(query(null, 2, null));
        assertEquals(2, first.count());
        assertEquals(4L, first.total());
        assertTrue(first.hasMore());
        assertEquals(2L, first.nextCursor());

        var second = service.rankComparison(query(null, 2, String.valueOf(first.nextCursor())));
        assertEquals(2, second.count());
        assertEquals(4L, second.total());
        assertFalse(second.hasMore());
        org.junit.jupiter.api.Assertions.assertNull(second.nextCursor());
    }

    @Test
    void validationFailsClosedWithStableCodes() {
        assertEquals("SCOPE_REQUIRED", assertThrows(CatalogException.class,
                () -> RankComparisonQuery.of(null, "物理", "本科一批", 2023, 2025, null, 20, null)).code());
        assertEquals("INVALID_SPAN", assertThrows(CatalogException.class,
                () -> RankComparisonQuery.of("示例省", "物理", "本科一批", 2015, 2025, null, 20, null)).code());
        assertEquals("INVALID_YEAR_RANGE", assertThrows(CatalogException.class,
                () -> RankComparisonQuery.of("示例省", "物理", "本科一批", 2025, 2023, null, 20, null)).code());
        assertEquals("INVALID_SCHOOL_IDS", assertThrows(CatalogException.class,
                () -> query("1;DROP", 20, null)).code());
        assertEquals("INVALID_CURSOR", assertThrows(CatalogException.class,
                () -> query(null, 20, "abc")).code());
    }
}
