const path = require("node:path");
const { getDefaultConfig } = require("expo/metro-config");

const config = getDefaultConfig(__dirname);
const root = path.join(__dirname, "..");

// The call screen's words, the languages and the logo are the website's own files, and the words take the
// app's name from app.config.json. That one stands in the main folder, and only whole folders can be
// watched. So the main folder is, and everything there that the app doesn't use is left out.
const only = (folder, names) => {
  const escaped = `${folder}/`.replace(/[|\\{}()[\]^$+*?.-]/g, "\\$&");
  return new RegExp(`^${escaped}(?!(?:${names.map((name) => name.replace(".", "\\.")).join("|")})(?:/|$))`);
};
config.watchFolders = [...config.watchFolders, root];
config.resolver.blockList = [
  ...[config.resolver.blockList ?? []].flat(),
  only(root, ["app.config.json", "mobile", "web"]),
  only(path.join(root, "web"), ["lib", "components"]),
  only(path.join(root, "web", "components"), ["logo"]),
];
module.exports = config;
