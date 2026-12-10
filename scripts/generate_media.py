"""Optional authoring tool. Committed WebM plays without FFmpeg or an encoder."""

import argparse
import base64
from pathlib import Path
from playwright.sync_api import sync_playwright
from app.browser_support import launch_options
from app.config import settings


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", default=str(settings.media_root / "welcome.webm"))
    args = parser.parse_args()
    with sync_playwright() as p:
        browser = p.chromium.launch(**launch_options())
        page = browser.new_page()
        encoded = page.evaluate("""async () => {
          const canvas = document.createElement('canvas'); canvas.width=960; canvas.height=540;
          const ctx = canvas.getContext('2d'); const chunks=[];
          const recorder=new MediaRecorder(canvas.captureStream(24),{mimeType:'video/webm;codecs=vp8'});
          recorder.ondataavailable=e=>chunks.push(e.data);
          const done=new Promise(resolve=>recorder.onstop=resolve);recorder.start();
          const start=performance.now();
          await new Promise(resolve=>{
            const draw=()=>{
              const elapsed=performance.now()-start;
              ctx.fillStyle='#142d4b';ctx.fillRect(0,0,960,540);
              ctx.fillStyle='#28559d';ctx.beginPath();ctx.arc(800,180,100+25*Math.sin(elapsed/400),0,Math.PI*2);ctx.fill();
              ctx.fillStyle='#ffffff';ctx.font='bold 66px sans-serif';ctx.fillText('Stagepass',64,210);
              ctx.font='32px sans-serif';ctx.fillText('A window into the live experience',64,275);
              ctx.fillStyle='#8ad7cd';ctx.fillRect(64,355,Math.min(elapsed/4000,1)*800,8);
              ctx.fillStyle='#c6d8ed';ctx.font='22px sans-serif';ctx.fillText('Original synthetic media / Local playback fixture',64,420);
              if(elapsed>=4000)resolve();else requestAnimationFrame(draw);
            };draw();
          });recorder.stop();await done;
          const bytes=new Uint8Array(await new Blob(chunks,{type:'video/webm'}).arrayBuffer());
          let binary='';for(const byte of bytes)binary+=String.fromCharCode(byte);return btoa(binary);
        }""")
        Path(args.output).parent.mkdir(parents=True, exist_ok=True)
        Path(args.output).write_bytes(base64.b64decode(encoded))
        browser.close()
        print(f"Created {args.output}")


if __name__ == "__main__":
    main()
