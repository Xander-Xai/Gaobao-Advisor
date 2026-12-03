package com.xsuperplay.gaobao.catalog;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertTrue;

import java.net.URI;
import java.net.http.HttpClient;
import java.net.http.HttpRequest;
import java.net.http.HttpResponse;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.boot.test.web.server.LocalServerPort;
import org.springframework.jdbc.core.JdbcTemplate;

@SpringBootTest(webEnvironment = SpringBootTest.WebEnvironment.RANDOM_PORT, properties = {
        "spring.datasource.url=jdbc:h2:mem:catalog_wire;MODE=MySQL;DB_CLOSE_DELAY=-1;NON_KEYWORDS=YEAR",
        "spring.datasource.username=sa", "spring.datasource.password="
})
class CatalogWireContractTest {
    @LocalServerPort int port;
    @Autowired JdbcTemplate jdbc;

    @BeforeEach
    void setUp() {
        jdbc.execute("DROP TABLE IF EXISTS admission_scores");
        jdbc.execute("DROP TABLE IF EXISTS majors");
        jdbc.execute("DROP TABLE IF EXISTS schools");
        jdbc.execute("CREATE TABLE schools (id BIGINT PRIMARY KEY, name VARCHAR(100), special_type VARCHAR(50), data_source_note VARCHAR(200))");
        jdbc.execute("CREATE TABLE majors (id BIGINT PRIMARY KEY, name VARCHAR(100))");
        jdbc.execute("CREATE TABLE admission_scores (id BIGINT PRIMARY KEY, school_id BIGINT, major_id BIGINT, province VARCHAR(20), year INT, batch VARCHAR(20), standardized_batch VARCHAR(20), subject_type VARCHAR(10), min_score INT, avg_score DOUBLE, max_score INT, min_rank INT, plan_count INT)");
        jdbc.update("INSERT INTO schools VALUES (1, 'Fictional', NULL, NULL)");
        jdbc.update("INSERT INTO majors VALUES (10, 'Fictional major')");
        jdbc.update("INSERT INTO admission_scores VALUES (1, 1, 10, 'Example', 2024, 'Batch', NULL, 'Science', 600, NULL, NULL, 2000, NULL)");
    }

    @Test
    void actualApplicationUsesSnakeCaseForResearchAdapter() throws Exception {
        var url = "http://127.0.0.1:" + port + "/api/v1/catalog/admissions"
                + "?school_id=1&major_id=10&year=2024&province=Example&subject_type=Science&batch=Batch&limit=100";
        var response = HttpClient.newHttpClient().send(
                HttpRequest.newBuilder(URI.create(url)).GET().build(), HttpResponse.BodyHandlers.ofString());
        assertEquals(200, response.statusCode());
        String body = response.body();
        assertTrue(body.contains("\"has_more\":false"));
        assertTrue(body.contains("\"next_cursor\":null"));
        assertTrue(body.contains("\"school_id\":1"));
        assertTrue(body.contains("\"major_id\":10"));
        assertTrue(body.contains("\"subject_type\":\"Science\""));
        assertTrue(body.contains("\"min_score\":600"));
        assertTrue(body.contains("\"max_score\":null"));
        assertTrue(body.contains("\"min_rank\":2000"));
        assertTrue(body.contains("\"synthetic\":false"));
    }
}
