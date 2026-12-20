module.exports = {
    flowFile: "flows.json",
    flowFilePretty: true,
    credentialSecret: process.env.NODE_RED_CREDENTIAL_SECRET || "zendock-local-dev-secret",
    uiPort: process.env.PORT || 1880,
    logging: {
        console: {
            level: "info",
            metrics: false,
            audit: false
        }
    },
    editorTheme: {
        projects: {
            enabled: false
        }
    },
    functionExternalModules: true,
    functionGlobalContext: {
        fs: require("fs"),
        path: require("path")
    },
    exportGlobalContextKeys: false
};
