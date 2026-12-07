# Cloud-Single-GUI

A desktop file manager for Proton Drive and Google Drive, built with Python and CustomTkinter.

Cloud-Single-GUI provides a dark, split-pane interface for browsing cloud storage, previewing text and images, uploading files or folders, and downloading selected items.

![Python](https://img.shields.io/badge/Python-3776AB?logo=python&logoColor=white)
![Platform](https://img.shields.io/badge/Linux-FCC624?logo=linux&logoColor=black)
![License: GPL v3](https://img.shields.io/badge/License-GPLv3-blue.svg)

## Features

- Browse **Proton Drive** and **Google Drive** from one interface
- Upload individual files or complete folders
- Download selected files and folders
- Preview text, Markdown, source code, and images
- Open downloaded previews with the system's default application
- Navigate cloud folders and inspect file metadata
- Persistent configuration under `~/.config/cloud-client`
- Automatic runtime setup for missing Proton Drive CLI support
- Create a standalone Linux binary with PyInstaller

## Providers

### Proton Drive

Uses the `proton-drive` command-line application to list, upload, and download files.

At startup, the app can download the Proton Drive Linux CLI automatically. Proton authentication is completed interactively with:

```bash
proton-drive login
```

The default Proton Drive root is `/my-files`.

### Google Drive

Uses the Google Drive API directly and requires OAuth credentials.

1. Open Google Cloud Console credentials.
2. Enable the Google Drive API.
3. Create an **OAuth client ID** for a desktop application.
4. Download the JSON file as `credentials.json`.
5. Open **Einstellungen** in the app.
6. Select the credentials file and choose **Google API verbinden**.

The generated OAuth token is stored locally in `~/.config/cloud-client/gdrive_token.json`.

## Requirements

- Linux
- Python 3
- Tkinter
- Internet access
- A Proton or Google account, depending on the provider used

The installer installs the required system packages and Python dependencies automatically.

## Installation

Clone the repository:

```bash
git clone https://github.com/papalooi44gamestudios-pixel/Cloud-single-GUI.git
cd Cloud-single-GUI
```

Make the scripts executable and run the installer:

```bash
chmod +x install.sh starter.sh setup_cloud.sh build.sh
./install.sh
```

## Run

```bash
./starter.sh
```

The starter script checks for the virtual environment and dependencies and runs `install.sh` if setup is incomplete.

You can also run the app directly after setup:

```bash
.venv/bin/python3 main.py
```

## Building

Create a standalone one-file Linux executable:

```bash
./build.sh
```

The executable is written to:

```text
dist/cloud-client
```

Run it with:

```bash
./dist/cloud-client
```

## Configuration

Configuration is stored in:

```text
~/.config/cloud-client/config.json
```

Default values:

```json
{
  "gdrive_credentials_path": "~/.config/cloud-client/credentials.json",
  "gdrive_token_path": "~/.config/cloud-client/gdrive_token.json",
  "download_dir": "~/Downloads"
}
```

The application creates this configuration automatically if it does not exist.

## Project Structure

| File | Purpose |
| --- | --- |
| `main.py` | CustomTkinter application and user interface |
| `providers.py` | Proton Drive and Google Drive provider implementations |
| `config.py` | Configuration and runtime setup |
| `install.sh` | System packages, virtual environment, and dependencies |
| `starter.sh` | Dependency check and application launcher |
| `build.sh` | PyInstaller standalone build |
| `setup_cloud.sh` | Interactive Proton or Google setup helper |

## Usage Notes

- Double-click an item to navigate into a folder.
- Select a file to load a preview.
- Use **Herunterladen** to save the selected item to the configured download folder.
- Use **Einstellungen** to configure Google credentials and check provider connections.
- Binary preview support depends on the available system application.

## Security

The application stores Google OAuth data and provider credentials in the local user configuration directory. Do not commit `credentials.json`, `gdrive_token.json`, or access tokens to source control.

## License

This project is licensed under the **GNU General Public License v3.0**. You can redistribute and modify it under the terms of the GPLv3.

See [LICENSE](LICENSE) for the full license text.
