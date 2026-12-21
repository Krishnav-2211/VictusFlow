# VictusFlow: type with your voice

Talk instead of typing, in almost any app on your Windows PC. It is free, it works without internet, and your voice never leaves your computer.

![VictusFlow home screen](docs/images/home.png)

You only need three things: **download it, install it, and hold a shortcut while you talk.** You do not need to install anything else.

---

## 1. Download

1. Open the **[download page](https://github.com/Krishnav-2211/VictusFlow/releases/latest)**.
2. Scroll down to **Assets** and click the file that looks like **`VictusFlow-Setup-0.5.1.exe`**. (Do not click "Source code". That is for programmers.)
3. If your browser asks whether to keep the file, choose **Keep**.

Works on Windows 10 and 11 (64-bit).

## 2. Install

1. Double-click the file you downloaded.
2. Windows may show a blue box that says **"Windows protected your PC"**. This is normal for apps made by independent creators, because Microsoft's seal of approval costs money. Click **More info**, then **Run anyway**.
3. Follow the installer (Next, then Install). It takes about a minute.
4. Open **VictusFlow** from the Start menu or the desktop icon.

That is all. The speech engine is already included.

## 3. Use it (the 10-second lesson)

1. Click anywhere you can type: Notepad, WhatsApp Web, Word, an email, a search box.
2. **Press and hold `Ctrl` + `Shift` + `Space`.**
3. Start talking. A small bar appears with moving lines. That means it is listening.
4. **Let go.** After a moment, your words appear where your cursor is.

**Hands-free:** double-tap the shortcut to keep listening without holding the keys. Press it once more to stop.

Not sure where to try it first? Open **Scratchpad** in the VictusFlow window and talk there.

---

## Make it yours

Open **Settings** in the VictusFlow window:

- **Language:** Auto, English or Hindi.
- **Microphone:** pick the one you actually use if the default is wrong.
- **Appearance:** choose a color theme (Victus Carbon, Neon Pulse or Ember).

VictusFlow keeps running quietly in the background. Look for its icon near the clock at the bottom right of your screen. Closing the window does not stop dictation. Right-click the icon and choose **Quit VictusFlow** when you want to close it completely.

---

## Questions people ask

**Is it really free?**
Yes.

**Does it need internet?**
No. Everything happens on your computer.

**Is my voice sent anywhere?**
No. There is no account and no cloud. Your dictation history stays on your PC, and you can clear it any time with the **Clear** button on the Home page.

**Why did Windows warn me when I installed it?**
Windows shows that warning for any app that has not paid for a certificate. VictusFlow is open source, which means anyone can read exactly what it does on its [GitHub page](https://github.com/Krishnav-2211/VictusFlow).

**Which apps does it work in?**
Almost anything where you can type. If an app was opened "as administrator", VictusFlow cannot type into it unless you also run VictusFlow as administrator (right-click its icon, then **Run as administrator**).

**The words are not perfect.**
Speak clearly in full sentences, stay close to your microphone, and check that **Language** and **Microphone** in Settings are right. The included speech model is chosen to be fast. Advanced users can swap in a more accurate one (see the [technical guide](README.md)).

**How do I update it?**
Download the newest installer from the [download page](https://github.com/Krishnav-2211/VictusFlow/releases/latest) and run it. Your settings are kept.

**How do I uninstall it?**
Open **Windows Settings**, then **Apps**, then **Installed apps**, find **VictusFlow**, and choose **Uninstall**. To also delete your saved history, open File Explorer, type `%APPDATA%` in the address bar, press Enter, and delete the **VictusFlow** folder.

---

## Something is not working?

| What is happening | What to try |
| --- | --- |
| Nothing happens when I hold the shortcut | Check that VictusFlow is running (its icon is near the clock). Another program might be using the same shortcut, so close it and try again. |
| The home page says "Whisper is not set up" | Go to **Settings**, find **Voice & Whisper**, and press **Auto-detect**. If it still fails, reinstall VictusFlow. |
| I hold the keys and talk, but no text appears | Click inside a text box first. If that app runs as administrator, run VictusFlow as administrator too. |
| It types the wrong words, or nothing | In **Settings**, choose your real **Microphone** and the right **Language**. |
| It is slow | The first time takes longest. A few seconds is normal, and older computers take longer. |
| A message says whisper-cli could not start | Install the free [Microsoft Visual C++ Redistributable (x64)](https://learn.microsoft.com/cpp/windows/latest-supported-vc-redist), then try again. |

Still stuck? **[Report a problem](https://github.com/Krishnav-2211/VictusFlow/issues/new)** and tell us what you did, what happened, and add a screenshot if you can. Please do not include anything private.

---

*Want the technical details (running from source, using a different Whisper model, building it yourself)? Read the [technical guide](README.md).*
