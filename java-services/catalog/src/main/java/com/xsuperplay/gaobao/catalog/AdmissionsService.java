package com.xsuperplay.gaobao.catalog;

import java.util.List;
import java.util.regex.Pattern;
import org.springframework.stereotype.Service;

/** Application layer for the deterministic admissions catalogue. */
@Service
public class AdmissionsService {
    private static final Pattern CURSOR = Pattern.compile("[0-9]{1,19}");

    private final AdmissionsRepository repository;

    public AdmissionsService(AdmissionsRepository repository) {
        this.repository = repository;
    }

    public AdmissionPage search(AdmissionQuery query) {
        long total = repository.count(query);
        List<AdmissionRecord> fetched = repository.page(query);
        boolean hasMore = fetched.size() > query.limit();
        List<AdmissionRecord> items = hasMore ? fetched.subList(0, query.limit()) : fetched;
        Long nextCursor = hasMore && !items.isEmpty() ? items.get(items.size() - 1).id() : null;
        return new AdmissionPage(List.copyOf(items), items.size(), total, nextCursor, hasMore, query);
    }

    public RankComparisonPage rankComparison(RankComparisonQuery query) {
        long total = repository.countComparable(query);
        long missing = repository.countMissingRank(query);
        List<AdmissionRecord> fetched = repository.pageComparable(query);
        boolean hasMore = fetched.size() > query.limit();
        List<AdmissionRecord> items = hasMore ? fetched.subList(0, query.limit()) : fetched;
        Long nextCursor = hasMore && !items.isEmpty() ? items.get(items.size() - 1).id() : null;
        return new RankComparisonPage(
                List.copyOf(items), items.size(), total, nextCursor, hasMore, query,
                missing, query.comparability());
    }

    public ScreeningPage screen(ScreeningQuery query) {
        long total = repository.screenCount(query);
        long missing = repository.screenMissingRank(query);
        List<AdmissionRecord> fetched = repository.screenPage(query);
        boolean hasMore = fetched.size() > query.limit();
        List<AdmissionRecord> items = hasMore ? fetched.subList(0, query.limit()) : fetched;
        Long nextCursor = hasMore && !items.isEmpty() ? items.get(items.size() - 1).id() : null;
        return new ScreeningPage(
                List.copyOf(items), items.size(), total, nextCursor, hasMore, query,
                missing, repository.meta());
    }

    public CatalogMeta meta() {
        return repository.meta();
    }

    public MajorPage majors(String q, String category, int limit, String cursor) {
        String query = text(q, 64, "q");
        String categoryValue = text(category, 50, "category");
        if (limit < 1 || limit > AdmissionQuery.MAX_LIMIT) {
            throw CatalogException.badRequest(
                    "INVALID_LIMIT", "limit must be between 1 and " + AdmissionQuery.MAX_LIMIT);
        }
        int pageSize = limit;
        Long cursorValue = cursor == null || cursor.isBlank() ? null : parseCursor(cursor);
        long total = repository.countMajors(query, categoryValue);
        List<MajorSummary> fetched = repository.pageMajors(query, categoryValue, pageSize, cursorValue);
        boolean hasMore = fetched.size() > pageSize;
        List<MajorSummary> items = hasMore ? fetched.subList(0, pageSize) : fetched;
        Long nextCursor = hasMore && !items.isEmpty() ? items.get(items.size() - 1).id() : null;
        return new MajorPage(List.copyOf(items), items.size(), total, nextCursor, hasMore);
    }

    private static Long parseCursor(String cursor) {
        String value = cursor.trim();
        if (!CURSOR.matcher(value).matches()) {
            throw CatalogException.badRequest("INVALID_CURSOR", "cursor must be a non-negative integer");
        }
        try {
            return Long.parseLong(value);
        } catch (NumberFormatException exc) {
            throw CatalogException.badRequest("INVALID_CURSOR", "cursor is out of range");
        }
    }

    private static String text(String value, int max, String field) {
        if (value == null) {
            return null;
        }
        String trimmed = value.trim();
        if (trimmed.isEmpty()) {
            return null;
        }
        if (trimmed.length() > max) {
            throw CatalogException.badRequest("INVALID_PARAMETER", field + " exceeds " + max + " characters");
        }
        return trimmed;
    }
}
