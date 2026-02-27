import os
import tempfile
import torch
import torchaudio
from fastapi import FastAPI, UploadFile, File
from fastapi.middleware.cors import CORSMiddleware
from qwen_asr import Qwen3ASRModel
from silero_vad import load_silero_vad, get_speech_timestamps

# 1. 啟動 FastAPI 服務並設定 CORS (給 VetScribe 前端跨域呼叫)
app = FastAPI()

app.add_middleware(
    CORSMiddleware,
    # 如果要讓任何電腦都能連線，且不需要 Cookie/Session 認證，可以將 allow_credentials 設為 False
    # 這樣就可以使用 allow_origins=["*"] 了
    allow_origins=["*"], 
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)

# 2. 載入模型（啟動伺服器時就會載入，會佔用記憶體/顯存）
print("正在載入 Qwen3-ASR 與 VAD 模型，請稍候...")
try:
    # 預設使用 1.7B 模型，視設備效能可更換大小
    asr_model = Qwen3ASRModel.from_pretrained("Qwen/Qwen3-ASR-1.7B") 
    vad_model = load_silero_vad()
    print("模型載入完成！伺服器準備就緒。")
except Exception as e:
    print(f"模型載入失敗: {e}")

# 3. 定義轉錄端點
@app.post("/api/transcribe")
async def transcribe(audio: UploadFile = File(...)):
    # 建立暫存檔存放上傳的音軌
    temp_ext = os.path.splitext(audio.filename)[1] or ".wav"
    with tempfile.NamedTemporaryFile(delete=False, suffix=temp_ext) as tmp:
        content = await audio.read()
        tmp.write(content)
        tmp_path = tmp.name

    try:
        # A. 預處理音檔並使用 VAD 切割 (避免長音檔 OOM)
        # 如果不是 wav，先用 ffmpeg 轉成 wav 避免 torchaudio dll 問題
        import subprocess, imageio_ffmpeg
        wav_path = tmp_path
        if not tmp_path.lower().endswith('.wav'):
            wav_path = tmp_path + "_converted.wav"
            ffmpeg_exe = imageio_ffmpeg.get_ffmpeg_exe()
            subprocess.run([ffmpeg_exe, "-y", "-i", tmp_path, "-ar", "16000", "-ac", "1", wav_path], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

        import soundfile as sf
        import torch
        data, sr = sf.read(wav_path, dtype='float32')
        if data.ndim == 1:
            wav = torch.tensor(data).unsqueeze(0)
        else:
            wav = torch.tensor(data).T
        
        # Qwen 與 Silero VAD 建議的採樣率通常為 16000Hz
        if sr != 16000:
            wav = torchaudio.functional.resample(wav, sr, 16000)
            
        # 轉換為單聲道
        if wav.shape[0] > 1:
            wav = wav.mean(dim=0, keepdim=True)
            
        print("開始進行 Voice Activity Detection (VAD) 分段...")
        speech_timestamps = get_speech_timestamps(wav[0], vad_model, sampling_rate=16000)
        
        full_transcript = []
        
        print(f"分段完成，共 {len(speech_timestamps)} 段。開始依序進行辨識...")
        
        # B. 依序將片段送給 Qwen-ASR 辨識
        for i, ts in enumerate(speech_timestamps):
            chunk = wav[:, ts['start']:ts['end']]
            
            # 將單一 chunk 寫入暫存檔
            chunk_path = f"temp_chunk_{i}.wav"
            import soundfile as sf
            sf.write(chunk_path, chunk.T.numpy(), 16000)
            
            try:
                # 進行辨識
                # 依據你的 qwen_asr 版本，呼叫方式可能略有不同，請確保 result 的格式正確解開
                result = asr_model.transcribe(chunk_path)
                
                # 取得文字結果 (假設 result 是 list of dicts 或單純 dict)
                if isinstance(result, list) and len(result) > 0:
                    text = result[0].get("text", "")
                elif isinstance(result, dict):
                    text = result.get("text", "")
                else:
                    text = str(result)
                    
                if text:
                    full_transcript.append(text)
                    print(f"片段 {i+1} 辨識完成: {text[:20]}...")
            except Exception as e:
                print(f"片段 {i+1} 辨識錯誤: {e}")
            finally:
                if os.path.exists(chunk_path):
                    os.remove(chunk_path)
                    
        final_text = " ".join(full_transcript)
        print("完整音檔辨識完畢。")
        return {"success": True, "text": final_text}

    except Exception as e:
        print(f"處理過程發生錯誤: {e}")
        return {"success": False, "error": str(e)}
        
    finally:
        # 清理原始上傳的暫存檔
        if os.path.exists(tmp_path):
            os.remove(tmp_path)
        if 'wav_path' in locals() and wav_path != tmp_path and os.path.exists(wav_path):
            try:
                os.remove(wav_path)
            except:
                pass
