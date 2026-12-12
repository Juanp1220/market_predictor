# Running the phone app (Windows)

The app has two parts:

- **The server** runs on your computer. It does all the math (Python).
- **The app** runs on your phone, through the free **Expo Go** app.

Your phone and computer must be on the **same Wi-Fi network**.

---

## Part 1: Start the server (on your computer)

You already set up Python for this project. Open Command Prompt in the `market-predictor` folder: click the folder's address bar, type `cmd`, and press Enter. Then run these one at a time:

```
.venv\Scripts\activate
pip install -r requirements.txt
python -m server
```

The `pip install` line adds the new packages (the web server and NBA data). You only need it once.

You'll see a box like this:

```
  Phone app server address:  http://192.168.1.25:8000
```

**Write that address down.** Keep this window open while you use the app.

If Windows asks **"Allow Python to communicate on networks?"**, check **Private networks** and click **Allow**.

**Quick test:** on your phone, open the browser and go to `http://YOUR-ADDRESS:8000/api/health`. If it shows `{"ok":true}`, the connection works.

---

## Part 2: Install the tools (one time only)

1. **Node.js:** go to **nodejs.org**, download the **LTS** version, and install it with the default options.
2. **Expo Go:** install it on your phone from the App Store or Google Play.

---

## Part 3: Create the app (one time only)

Open a **second** Command Prompt in the `market-predictor` folder (leave the server window running). Run these one at a time:

```
npx create-expo-app@latest PredictorApp --template blank
```
If it asks to install `create-expo-app`, type `y` and press Enter. This takes a couple of minutes.

```
cd PredictorApp
npx expo install react-native-svg react-native-safe-area-context @react-native-async-storage/async-storage
xcopy ..\mobile . /E /Y /I
```

The last line copies this project's app code into the new app. If it asks "File or Directory?", type `F`.

---

## Part 4: Open it on your phone

In the same window (inside `PredictorApp`):

```
npx expo start
```

A **QR code** appears.

- **iPhone:** open the Camera app, point it at the QR code, and tap the banner.
- **Android:** open Expo Go and tap **Scan QR code**.

The app opens on the **Settings** tab. Type the server address from Part 1, for example `http://192.168.1.25:8000`, and tap **Save & test connection**. When you see "Connected!", you're done.

On iPhone, if it asks to let Expo Go **find devices on your local network**, tap **Allow**.

---

## Every time after that

You need **two** Command Prompt windows:

1. **Server**, in the `market-predictor` folder:
   ```
   .venv\Scripts\activate
   python -m server
   ```
2. **App**, in `market-predictor\PredictorApp`:
   ```
   npx expo start
   ```
   Then scan the QR code again.

---

## Troubleshooting

| Problem | Fix |
|---|---|
| "Can't reach the server" | The server window must be open. The phone must be on the same Wi-Fi (not cellular). Check the address in Settings. Allow Python through Windows Firewall: search **"Allow an app through Windows Firewall"** and check Python for **Private**. |
| School or public Wi-Fi blocks it | Many campus networks block device-to-device traffic. Use home Wi-Fi or your phone's hotspot. |
| QR code won't open the app | Run `npx expo start --tunnel` instead. |
| First NBA load is slow | The first time, it downloads 5 seasons of games (a few minutes). After that they're cached in the `data` folder. |
| Red error screen in the app | Take a screenshot of it and of the server window. |
