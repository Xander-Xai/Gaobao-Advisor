package com.xsuperplay.gaobao.catalog;

import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RequestParam;
import org.springframework.web.bind.annotation.RestController;

/**
 * Deterministic admissions-history read API.
 *
 * Every endpoint is a bounded, parameterized read over the existing MySQL
 * tables. No endpoint writes, calls a model, or returns private conversation
 * data. The Python data API remains the contract owner for its own routes;
 * this is the Java service's additive catalogue surface.
 */
@RestController
@RequestMapping("/api/v1/catalog")
public class AdmissionsController {
    private final AdmissionsService service;

    public AdmissionsController(AdmissionsService service) {
        this.service = service;
    }

    @GetMapping("/admissions")
    public AdmissionPage search(
            @RequestParam(required = false) String province,
            @RequestParam(required = false) Integer year,
            @RequestParam(name = "subject_type", required = false) String subjectType,
            @RequestParam(name = "school_id", required = false) Long schoolId,
            @RequestParam(name = "major_id", required = false) Long majorId,
            @RequestParam(name = "min_score_gte", required = false) Integer minScoreGte,
            @RequestParam(name = "min_score_lte", required = false) Integer minScoreLte,
            @RequestParam(name = "min_rank_gte", required = false) Integer minRankGte,
            @RequestParam(name = "min_rank_lte", required = false) Integer minRankLte,
            @RequestParam(required = false) String batch,
            @RequestParam(defaultValue = "20") int limit,
            @RequestParam(required = false) String cursor) {
        return service.search(AdmissionQuery.of(
                province, year, subjectType, schoolId, majorId,
                minScoreGte, minScoreLte, minRankGte, minRankLte, batch, limit, cursor));
    }

    @GetMapping("/screen")
    public ScreeningPage screen(
            @RequestParam(required = false) String province,
            @RequestParam(name = "subject_type", required = false) String subjectType,
            @RequestParam(name = "from_year", required = false) Integer fromYear,
            @RequestParam(name = "to_year", required = false) Integer toYear,
            @RequestParam(name = "school_id", required = false) Long schoolId,
            @RequestParam(name = "major_id", required = false) Long majorId,
            @RequestParam(required = false) String batch,
            @RequestParam(name = "min_score_gte", required = false) Integer minScoreGte,
            @RequestParam(name = "min_score_lte", required = false) Integer minScoreLte,
            @RequestParam(name = "min_rank_gte", required = false) Integer minRankGte,
            @RequestParam(name = "min_rank_lte", required = false) Integer minRankLte,
            @RequestParam(required = false) String level,
            @RequestParam(name = "school_type", required = false) String schoolType,
            @RequestParam(required = false, defaultValue = "20") Integer limit,
            @RequestParam(required = false) Long cursor) {
        return service.screen(new ScreeningQuery(
                province, subjectType, fromYear, toYear, schoolId, majorId, batch,
                minScoreGte, minScoreLte, minRankGte, minRankLte, level, schoolType, limit, cursor));
    }

    @GetMapping("/rank-comparison")
    public RankComparisonPage rankComparison(
            @RequestParam(required = false) String province,
            @RequestParam(name = "subject_type", required = false) String subjectType,
            @RequestParam(required = false) String batch,
            @RequestParam(name = "from_year", required = false) Integer fromYear,
            @RequestParam(name = "to_year", required = false) Integer toYear,
            @RequestParam(name = "school_ids", required = false) String schoolIds,
            @RequestParam(defaultValue = "20") int limit,
            @RequestParam(required = false) String cursor) {
        return service.rankComparison(RankComparisonQuery.of(
                province, subjectType, batch, fromYear, toYear, schoolIds, limit, cursor));
    }

    @GetMapping("/schools/{schoolId}/admissions")
    public AdmissionPage schoolHistory(
            @PathVariable long schoolId,
            @RequestParam(required = false) Integer year,
            @RequestParam(required = false) String province,
            @RequestParam(name = "subject_type", required = false) String subjectType,
            @RequestParam(defaultValue = "20") int limit,
            @RequestParam(required = false) String cursor) {
        return service.search(AdmissionQuery.forSchool(schoolId, year, province, subjectType, limit, cursor));
    }

    @GetMapping("/majors")
    public MajorPage majors(
            @RequestParam(required = false) String q,
            @RequestParam(required = false) String category,
            @RequestParam(defaultValue = "20") int limit,
            @RequestParam(required = false) String cursor) {
        return service.majors(q, category, limit, cursor);
    }

    @GetMapping("/meta")
    public CatalogMeta meta() {
        return service.meta();
    }
}
