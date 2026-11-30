// Numer wersji dodatku z ha-addon/config.yaml, wstawiany przy budowaniu.
// W obrazie Dockera plik jest kopiowany obok frontendu (Dockerfile).
import addonConfig from "../../../ha-addon/config.yaml?raw";

export const APP_VERSION = addonConfig.match(/^version:\s*"([^"]+)"/m)?.[1] ?? "";
