# Google Home for OpenDeck

Use a Linux OpenDeck 6+ key to send a text command through the Google Assistant SDK.
This is an experimental personal-use plugin. It needs internet access and a Google
account with access to the devices. No Home Assistant server is required.

## Set up Google access

Use the same Google Cloud project throughout. Sign in with an account that can
control the light in Google Home. Try saying “Turn on Desk lamp” to Assistant
first, replacing Desk lamp with your device name.

### 1. Enable the API

1. Open the [Google Assistant API](https://console.cloud.google.com/apis/library/embeddedassistant.googleapis.com).
2. Select or create a project, then click **Enable**.
3. Open [Google Auth Platform](https://console.cloud.google.com/auth/overview).
   If prompted, click **Get started**, enter an app name and support email,
   choose **External** for a personal Gmail account, and finish the contact
   and consent steps.

### 2. Add yourself as a tester

1. Open [Audience](https://console.cloud.google.com/auth/audience).
2. For an external app in **Testing**, scroll to **Test users**.
3. Click **Add users**, enter the email you use for Google Home, and click **Save**.
   You can keep the app in testing for personal use.

### 3. Add the Assistant permission

1. Open [Data Access](https://console.cloud.google.com/auth/scopes) and click
   **Add or remove scopes**. In the credentials wizard this is under **Scopes**.
2. Select the following scope or paste it into the manual entry field and add it.

   ```text
   https://www.googleapis.com/auth/assistant-sdk-prototype
   ```

3. Click **Update**, then **Save** or **Save and continue**.

### 4. Download the Desktop OAuth client

1. Open [Clients](https://console.cloud.google.com/auth/clients) and click **Create client**.
2. Select **Desktop app** and name it **OpenDeck Google Home**.
3. Click **Create** and download the JSON to `~/Downloads` or `~/Pobrane`.
   Keep the file private and outside the repository.

### 5. Install dependencies and sign in

1. On the computer running OpenDeck, install uv or Python 3.13 with venv and pip.
2. Open a terminal in this repository and run the following command.

   ```sh
   ./setup.sh
   ```

   Setup looks for exactly one `client_secret*.json` across the two download
   folders. If you have multiple files or renamed yours, pass its actual path,
   for example `./setup.sh ~/Downloads/client_secret.json`.
3. Leave the terminal open. In the browser choose the account you added as a
   tester, check the app name and requested access, and approve the request.
4. Wait for sign-in to complete. If Google shows **403 access_denied** and
   says only approved testers can sign in, check the project and email in
   step 2. Save the user, stop the waiting setup with Ctrl+C, and run it
   again. Use the new browser tab.

### 6. Install and test the key

1. Run `./build-zip.sh`. In OpenDeck choose **Plugins → Install from file**
   and select `dist/GoogleHome.zip`. If this version is already installed,
   just restart OpenDeck after setup.
2. Drag **Google Home → Control device** onto a key. Click **Check again**
   and look for **Google credentials found**. This checks for the local file.
3. Choose **Turn on** and enter the device name or use **Find local devices**.
4. Check the command preview and press the key. Verify the light physically,
   then try **Turn off** before testing **Toggle**.

### Find local devices

1. Connect the computer to the same local network as your devices.
2. Choose **Toggle**, **Turn on**, or **Turn off** and click **Find local devices**.
3. Wait about six seconds. Select a result to fill in the device field.
   Edit the name to match Google Home. Selecting a result saves the key
   without sending a command.

For supported **Govee** Wi-Fi devices, open Govee Home, select the device,
open its settings and enable [LAN Control](https://app-h5.govee.com/user-manual/wlan-guide).
Scan again on the same LAN. Responses show a model and local address.

For **LEDVANCE SMART+**, the exact model matters. The plugin checks for Matter
advertisements and listens for Tuya Wi-Fi broadcasts on UDP ports
6666 and 6667. It also requests discovery on UDP port 7000 for compatible Wi-Fi devices. These are generic protocol matches, not proof of brand or device
type. Zigbee and Bluetooth bulbs may have no individual network listing.
Network identifiers are read-only hints. Enter the Google Home name manually
when no friendly name is available.

Discovery uses local mDNS advertisements for Google Cast, HomeKit, Hue bridges,
Shelly, ESPHome, WLED and Home Assistant. It needs no additional Google scope.
Groups or bridges may appear instead of individual lights. Cloud-only devices
and networks that block multicast may yield no matches. Manual names still work.
The list is separate from your Google Home inventory. Commands still go through
Google Assistant and require sign-in and internet access.

## Keys

Choose **Key icon** to change the artwork for just that key. The default is the
[multicolor Google G](https://www.gstatic.com/images/branding/productlogos/googleg/v6/24px.svg).
The other 15 icons include the original home, lights, media and climate controls.
The inset border turns red for sign-in and request errors.

Choose **Turn on**, **Turn off** or **Toggle** and enter a device name.
These presets use English. For another language or an action like
“Start the living room vacuum”, select **Custom** and enter the
whole request and optionally a supported language code. Toggle relies on
Assistant understanding that phrase. Use separate on and off keys if needed.

**Sent** means the Assistant request completed. Assistant can reject a command
or return no text. The plugin cannot confirm device state or enumerate your Google Home account.
Device and language support varies. Avoid safety-critical actions and only
import trusted profiles, since key settings contain commands sent as your account.

## Troubleshooting

If OpenDeck displays a startup warning, run setup on that computer and restart
OpenDeck. It needs access to `~/.local/share/opendeck-google-home/venv` and
`~/.config/opendeck-google-home/credentials.json`.

**Sign in** means credentials are missing. For **Error**, check connectivity,
API access and consent, then run setup again if authorization expired.
Testing-mode consent may require frequent sign-in. To disconnect, revoke the
app's access in your Google account and remove the local credentials file.
Never share that file or the OAuth client JSON.

## Development

From a virtual environment install `requirements.txt` plus `websockets` for
the mock server. Run `./build-zip.sh` then `python -m unittest -v` with
`unzip` installed. Tests use an isolated home and do not control real devices.

[Google Assistant SDK](https://developers.google.com/assistant/sdk) ·
[Python text client](https://pypi.org/project/gassist-text/)
