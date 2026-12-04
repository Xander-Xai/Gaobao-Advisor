package com.xsuperplay.gaobao.catalog;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertNull;
import static org.junit.jupiter.api.Assertions.assertThrows;
import static org.junit.jupiter.api.Assertions.assertTrue;

import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.jdbc.core.namedparam.NamedParameterJdbcTemplate;
import org.springframework.jdbc.datasource.DriverManagerDataSource;

class AdmissionsRepositoryTest {
    private AdmissionsRepository repository;
    private AdmissionsService service;

    @BeforeEach
    void setUp() {
        var ds = new DriverManagerDataSource(
                "jdbc:h2:mem:gaobao_admissions;MODE=MySQL;DB_CLOSE_DELAY=-1;NON_KEYWORDS=YEAR", "sa", "");
        var jdbc = new JdbcTemplate(ds);
        jdbc.execute("DROP TABLE IF EXISTS admission_scores");
        jdbc.execute("DROP TABLE IF EXISTS enrollment_plans");
        jdbc.execute("DROP TABLE IF EXISTS majors");
        jdbc.execute("DROP TABLE IF EXISTS dataset_snapshots");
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
        jdbc.execute("""
                CREATE TABLE dataset_snapshots (
                    id BIGINT PRIMARY KEY, dataset_version VARCHAR(20), profile VARCHAR(20),
                    source_note VARCHAR(200), generated_at TIMESTAMP, is_synthetic INT
                )
                """);
        jdbc.update("""
                INSERT INTO schools VALUES
                (1,'星河大学（合成）','示例省','星城','普通','综合',NULL,0,0,0,'SYNTHETIC_DEMO_DATA','仅用于演示'),
                (2,'自有数据大学','其他省','新城','双一流','综合',5,0,0,1,NULL,'须核验授权')
                """);
        jdbc.update("""
                INSERT INTO majors VALUES
                (10,'计算机科学与技术','工学','计算机类','本科',1),
                (11,'临床医学','医学','临床医学类','本科',0)
                """);
        jdbc.update("""
                INSERT INTO admission_scores VALUES
                (1,1,10,'示例省',2024,'本科一批',NULL,'物理',650,660.5,670,1000,5),
                (2,1,11,'示例省',2025,'本科一批',NULL,'物理',640,648.0,655,2000,3),
                (3,2,10,'其他省',2025,'本科一批',NULL,'历史',600,610.0,620,500,4),
                (4,2,NULL,'其他省',2025,'本科一批',NULL,'历史',590,595.0,600,800,2)
                """);
        jdbc.update("""
                INSERT INTO dataset_snapshots VALUES
                (1,'v1','SYNTHETIC_DEMO','demo source',TIMESTAMP '2026-12-02 00:00:00',1)
                """);
        repository = new AdmissionsRepository(new NamedParameterJdbcTemplate(ds));
        service = new AdmissionsService(repository);
    }

    @Test
    void combinedFiltersAreParameterizedAndBounded() {
        var page = service.search(AdmissionQuery.of("示例省", null, "物理", null, null, null, null, null, null, null, 20, null));
        assertEquals(2, page.count());
        assertEquals(2L, page.total());
        assertTrue(page.items().stream().allMatch(AdmissionRecord::synthetic));
        assertEquals(2_000, page.items().get(1).minRank());
        assertEquals("计算机科学与技术", page.items().get(0).majorName());
        assertEquals("临床医学", page.items().get(1).majorName());
    }

    @Test
    void scoreAndRankRangesSelectTheCohort() {
        var page = service.search(AdmissionQuery.of(
                null, 2025, null, null, null, 595, 645, 400, 2100, null, 20, null));
        assertEquals(2, page.count());
        assertTrue(page.items().stream().allMatch(r -> r.year() == 2025));
    }

    @Test
    void cursorPaginationIsStableAndReportsMore() {
        var first = service.search(AdmissionQuery.of("示例省", null, null, null, null, null, null, null, null, null, 1, null));
        assertEquals(2L, first.total());
        assertEquals(1, first.count());
        assertTrue(first.hasMore());
        assertEquals(first.items().get(0).id(), first.nextCursor());

        var second = service.search(AdmissionQuery.of(
                "示例省", null, null, null, null, null, null, null, null, null, 1, String.valueOf(first.nextCursor())));
        assertEquals(1, second.count());
        assertFalse(second.hasMore());
        assertNull(second.nextCursor());
    }

    @Test
    void schoolHistoryUsesSameGrain() {
        var page = service.search(AdmissionQuery.forSchool(2, null, null, "历史", 20, null));
        assertEquals(2, page.count());
        assertTrue(page.items().stream().anyMatch(r -> r.majorId() == null));
        assertTrue(page.items().stream().anyMatch(r -> r.majorId() != null));
    }

    @Test
    void invalidQueriesFailClosedWithStableCodes() {
        var missingScope = assertThrows(CatalogException.class,
                () -> AdmissionQuery.of(null, null, null, null, null, null, null, null, null, null, 20, null));
        assertEquals("SCOPE_REQUIRED", missingScope.code());

        var badCursor = assertThrows(CatalogException.class,
                () -> AdmissionQuery.of("示例省", null, null, null, null, null, null, null, null, null, 20, "1;DROP"));
        assertEquals("INVALID_CURSOR", badCursor.code());

        var badRange = assertThrows(CatalogException.class,
                () -> AdmissionQuery.of(null, 2025, null, null, null, 650, 600, null, null, null, 20, null));
        assertEquals("INVALID_RANGE", badRange.code());
    }

    @Test
    void metaReportsRecordedProvenanceAndVocabulary() {
        var meta = service.meta();
        assertEquals("SYNTHETIC_DEMO", meta.profile());
        assertEquals("v1", meta.datasetVersion());
        assertTrue(meta.synthetic());
        assertEquals(java.util.List.of(2025, 2024), meta.years());
        assertEquals(java.util.List.of("其他省", "示例省"), meta.provinces());
        assertEquals(java.util.List.of("历史", "物理"), meta.subjectTypes());
    }

    @Test
    void majorsAreSearchedAndPaged() {
        var page = service.majors("计算机", null, 20, null);
        assertEquals(1, page.count());
        assertEquals("计算机科学与技术", page.items().get(0).name());
        assertTrue(page.items().get(0).hot());

        var all = service.majors(null, null, 1, null);
        assertEquals(2L, all.total());
        assertTrue(all.hasMore());
        var next = service.majors(null, null, 1, String.valueOf(all.nextCursor()));
        assertEquals(1, next.count());
        assertFalse(next.hasMore());
    }

    @Test
    void searchTextIsNotInterpretedAsSql() {
        assertEquals(0, service.majors("' OR 1=1 --", null, 20, null).count());
    }

    @Test
    void screeningFiltersByScopeScoreAndProvenance() {
        var query = new ScreeningQuery(
                "示例省", "物理", 2024, 2025, null, null, null,
                null, null, null, null, null, null, 20, null);
        var page = service.screen(query);
        assertEquals(2, page.total());
        assertEquals(2, page.count());
        assertFalse(page.hasMore());
        assertEquals(0, page.missingRankCount());
        assertTrue(page.provenance().synthetic());

        var scored = service.screen(new ScreeningQuery(
                "示例省", "物理", 2024, 2025, null, null, null,
                645, null, null, null, null, null, 20, null));
        assertEquals(1, scored.count());
        assertEquals(Integer.valueOf(650), scored.items().get(0).minScore());
    }

    @Test
    void screeningCursorPaginationIsStable() {
        var first = service.screen(new ScreeningQuery(
                "示例省", "物理", 2024, 2025, null, null, null,
                null, null, null, null, null, null, 1, null));
        assertEquals(2, first.total());
        assertEquals(1, first.count());
        assertTrue(first.hasMore());
        assertEquals(1L, first.nextCursor());

        var second = service.screen(new ScreeningQuery(
                "示例省", "物理", 2024, 2025, null, null, null,
                null, null, null, null, null, null, 1, first.nextCursor()));
        assertEquals(1, second.count());
        assertFalse(second.hasMore());
        assertEquals(2L, second.items().get(0).id());
    }

    @Test
    void screeningRejectsMissingScope() {
        assertThrows(CatalogException.class, () -> new ScreeningQuery(
                null, "物理", 2024, 2025, null, null, null,
                null, null, null, null, null, null, 20, null));
    }
}
