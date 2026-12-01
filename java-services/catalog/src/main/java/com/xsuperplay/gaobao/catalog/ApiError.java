package com.xsuperplay.gaobao.catalog;

/** Stable error envelope shared by every catalog endpoint. */
public record ApiError(String code, String message) {}
