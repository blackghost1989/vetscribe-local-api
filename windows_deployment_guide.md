# VetScribe 本機 Qwen-ASR 部署指南

如果您想在其他診所內的 Windows 電腦上部署 VetScribe 的語音辨識後端（Qwen-ASR），請按照本指南操作。

本指南已融入我們在測試時發現的「**Windows Pytorch DLL 缺失防雷機制**」，包含移除有害的 `torchcodec` 以及使用 `soundfile` 和 `imageio-ffmpeg` 作為音訊處理解碼器。

---

## 步驟一：準備環境

1. **安裝 Python**
   請確保已在電腦上安裝 Python（建議版本 3.10 或 3.11），並在安裝時勾選「Add Python to PATH」。

2. **下載專案檔案**
   將這個 `vetscribe` 資料夾（至少需要裡面的 `server.py`）複製到新電腦上。

3. **開啟終端機**
   在該資料夾內開啟命令提示字元 (cmd) 或 PowerShell。

4. **建立虛擬環境並啟動**
   ```bash
   python -m venv venv
   .\venv\Scripts\activate
   ```

---

## 步驟二：安裝與修正依賴套件

不要直接無腦安裝所有最新的 AI 套件，請依照以下順序執行，以避開 Windows 處理音檔的 Bug：

**1. 安裝核心套件：**
```bash
pip install fastapi uvicorn python-multipart qwen-asr silero_vad
```

**2. 安裝音訊處理救援套件：**
```bash
pip install soundfile imageio-ffmpeg numpy
```

**3. 【最重要】強制解除安裝會導致當機的 Torchcodec：**
由於 `qwen-asr` 和 `torchaudio` 會偷偷預設載入 `torchcodec`，而它在 Windows 經常少 DLL 導致整個伺服器崩潰。請**務必**執行此指令斬草除根：
```bash
pip uninstall -y torchcodec
```
*(如果顯示找不到該套件，代表系統很乾淨，可以忽略)*

---

## 步驟三：啟動 API 伺服器

完成安裝後，就可以啟動伺服器了。

```bash
uvicorn server:app --host 0.0.0.0 --port 8000
```

> **注意：第一次啟動時，程式會在背景自動下載 Qwen3-ASR 模型（約 3.5 GB），畫面可能會卡住 5~10 分鐘，請耐心等待。**
> 直到畫面出現 `Application startup complete.`，才代表伺服器真正上線！

---

## 步驟四：讓其他電腦或手機連線 (推薦使用 Ngrok)

如果您希望診所的其他電腦或手機，可以直接打開雲端的 `https://vetscribe...pages.dev/` 並使用這台電腦的運算能力，您必須將本機 API 加上 HTTPS 暴露到外網。

1. 到 [Ngrok 官網](https://ngrok.com/) 註冊並下載 Ngrok。
2. 保持剛才的 `uvicorn` 伺服器在背景運作，**開一個新的終端機視窗**。
3. 執行指令：
   ```bash
   ngrok http 8000
   ```
4. Ngrok 會給您一串像 `https://xxxx-xxxx.ngrok-free.app` 的網址。
5. **在任何手機或電腦上**打開 VetScribe 網頁，進入「設定」>「AI 服務提供者」選「本機 API」，並將該 Ngrok 網址貼上即可！
