# Getac VoxCPM2 Speaker 1.0.0.0 · 免 Speaker Key 版

搭配 Getac AI PowerPoint Studio v1.3.1.97。沿用現有 8700 服務、模型、鎖與 API_KEY。沒有另設 Speaker Key。若原服務無 API_KEY，所有能連到此埠的用戶都能送出合成工作，請限可信內網並限制來源，不要直接公開。建議使用 HTTPS，僅合成本人或已獲授權的聲音。伺服器在合成時會接收文字與參考錄音，使用暫存 WAV。

## 安裝

在有 Docker 權限與 Python 3.9 以上的主機，從本目錄執行。預設容器 getac-voxcpm2-api，讀取 /app/server.py。

    python3 install.py --check

如顯示 Already installed 且之前已裝有金鑰版，先從原版安裝目錄執行 python3 install.py --rollback，再回到本目錄檢查。其他不相容訊息請先停止。檢查會核對程式結構及語法，尚未在實際 v1.0.0.3 驗證。

看到 Source layout and syntax OK，確認沒有語音工作，再執行

    python3 install.py --apply

安裝會備份原始碼並修改容器可寫層，重新啟動語音服務。保留本目錄中的備份與雜湊，勿提交到 Git。重建容器後需重裝。看到 Ready 後，在 Studio 的 VoxCPM2「我的聲音」按「檢查個人音色服務」，再錄音並試聽新句子。若原服務有 API_KEY，請在原 TTS 設定保留金鑰。GET /v1/getac/speaker 不執行 GPU 推論。

## 還原

在同一個目錄於沒有工作時執行，再測試原有語音。

    python3 install.py --rollback

開發測試可用 python3 -B -m unittest -v，需 fastapi、numpy、httpx。使用模擬模型及模擬容器。
