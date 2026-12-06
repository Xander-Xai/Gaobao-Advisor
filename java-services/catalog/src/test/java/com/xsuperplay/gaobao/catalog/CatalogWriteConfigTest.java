package com.xsuperplay.gaobao.catalog;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertNotEquals;
import static org.junit.jupiter.api.Assertions.assertThrows;
import static org.junit.jupiter.api.Assertions.assertTrue;

import org.junit.jupiter.api.Test;
import org.springframework.boot.jdbc.autoconfigure.DataSourceProperties;
import org.springframework.mock.env.MockEnvironment;

class CatalogWriteConfigTest {

    private static DataSourceProperties reader() {
        DataSourceProperties read = new DataSourceProperties();
        read.setUrl("jdbc:mysql://reader:3306/gaobao");
        read.setUsername("gaobao_reader");
        read.setPassword("reader-secret");
        return read;
    }

    @Test
    void completeWriterConfigIsUsedAsIs() {
        MockEnvironment env = new MockEnvironment()
                .withProperty("CATALOG_WRITE_JDBC_URL", "jdbc:mysql://writer:3306/gaobao")
                .withProperty("CATALOG_WRITE_USER", "gaobao_writer")
                .withProperty("CATALOG_WRITE_PASSWORD", "writer-secret");

        CatalogDataSourceConfig.WriterConfig config =
                CatalogDataSourceConfig.resolveWriterConfig(env, reader());

        assertEquals(CatalogDataSourceConfig.WriterConfig.Mode.CONFIGURED, config.mode);
        assertEquals("jdbc:mysql://writer:3306/gaobao", config.url);
        assertEquals("gaobao_writer", config.username);
        assertEquals("writer-secret", config.password);
    }

    @Test
    void completeWriterConfigStillWinsWhenWriteExplicitlyDisabled() {
        MockEnvironment env = new MockEnvironment()
                .withProperty("CATALOG_WRITE_ENABLED", "false")
                .withProperty("CATALOG_WRITE_JDBC_URL", "jdbc:mysql://writer:3306/gaobao")
                .withProperty("CATALOG_WRITE_USER", "gaobao_writer")
                .withProperty("CATALOG_WRITE_PASSWORD", "writer-secret");

        CatalogDataSourceConfig.WriterConfig config =
                CatalogDataSourceConfig.resolveWriterConfig(env, reader());

        assertEquals(CatalogDataSourceConfig.WriterConfig.Mode.CONFIGURED, config.mode);
        assertEquals("gaobao_writer", config.username);
    }

    @Test
    void incompleteWriterConfigWithFallbackDisabledFailsFast() {
        MockEnvironment env = new MockEnvironment()
                .withProperty("CATALOG_WRITE_JDBC_URL", "jdbc:mysql://writer:3306/gaobao");

        IllegalStateException failure = assertThrows(
                IllegalStateException.class, () -> CatalogDataSourceConfig.resolveWriterConfig(env, reader()));

        assertTrue(failure.getMessage().contains("CATALOG_WRITE_USER"));
        assertTrue(failure.getMessage().contains("CATALOG_WRITE_PASSWORD"));
        assertTrue(failure.getMessage().contains("CATALOG_WRITE_ALLOW_READER_FALLBACK"));
    }

    @Test
    void blankPasswordIsTreatedAsMissingAndFailsClosed() {
        MockEnvironment env = new MockEnvironment()
                .withProperty("CATALOG_WRITE_JDBC_URL", "jdbc:mysql://writer:3306/gaobao")
                .withProperty("CATALOG_WRITE_USER", "gaobao_writer")
                .withProperty("CATALOG_WRITE_PASSWORD", "   ");

        IllegalStateException failure = assertThrows(
                IllegalStateException.class, () -> CatalogDataSourceConfig.resolveWriterConfig(env, reader()));

        assertTrue(failure.getMessage().contains("CATALOG_WRITE_PASSWORD"));
    }

    @Test
    void explicitFallbackOptInUsesReaderCredentials() {
        MockEnvironment env = new MockEnvironment()
                .withProperty("CATALOG_WRITE_ALLOW_READER_FALLBACK", "true")
                .withProperty("CATALOG_WRITE_USER", "gaobao_writer");

        CatalogDataSourceConfig.WriterConfig config =
                CatalogDataSourceConfig.resolveWriterConfig(env, reader());

        assertEquals(CatalogDataSourceConfig.WriterConfig.Mode.READER_FALLBACK, config.mode);
        assertEquals("gaobao_reader", config.username);
        assertEquals("reader-secret", config.password);
    }

    @Test
    void noWriterConfigAndNoOverrideDisablesWriteWithoutReaderFallback() {
        CatalogDataSourceConfig.WriterConfig config =
                CatalogDataSourceConfig.resolveWriterConfig(new MockEnvironment(), reader());

        assertEquals(CatalogDataSourceConfig.WriterConfig.Mode.DISABLED, config.mode);
        assertEquals(CatalogDataSourceConfig.DISABLED_WRITE_URL, config.url);
        assertNotEquals("gaobao_reader", config.username);
        assertNotEquals("reader-secret", config.password);
    }

    @Test
    void explicitDisableWithoutWriterConfigDoesNotFail() {
        MockEnvironment env = new MockEnvironment().withProperty("CATALOG_WRITE_ENABLED", "false");

        CatalogDataSourceConfig.WriterConfig config =
                CatalogDataSourceConfig.resolveWriterConfig(env, reader());

        assertEquals(CatalogDataSourceConfig.WriterConfig.Mode.DISABLED, config.mode);
    }

    @Test
    void explicitEnableWithoutWriterConfigFailsFast() {
        MockEnvironment env = new MockEnvironment().withProperty("CATALOG_WRITE_ENABLED", "true");

        IllegalStateException failure = assertThrows(
                IllegalStateException.class, () -> CatalogDataSourceConfig.resolveWriterConfig(env, reader()));

        assertTrue(failure.getMessage().contains("CATALOG_WRITE_JDBC_URL"));
    }

    @Test
    void malformedEnableFlagFailsClosed() {
        MockEnvironment env = new MockEnvironment().withProperty("CATALOG_WRITE_ENABLED", "yes");

        assertThrows(IllegalStateException.class,
                () -> CatalogDataSourceConfig.resolveWriterConfig(env, reader()));
    }
}
