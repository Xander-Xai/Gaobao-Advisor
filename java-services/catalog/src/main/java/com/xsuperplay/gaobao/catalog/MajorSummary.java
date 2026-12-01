package com.xsuperplay.gaobao.catalog;

/** Read-only major catalogue entry. */
public record MajorSummary(
        long id,
        String name,
        String category,
        String subCategory,
        String educationLevel,
        boolean hot) {}
