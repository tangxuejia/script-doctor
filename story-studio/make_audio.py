"""Generate bounded offline Mandarin speech and SRT from validated timeline."""
import json, pathlib, subprocess, wave, sys
from episode_plan import load

def run(*args):subprocess.run(args,check=True,stdout=subprocess.DEVNULL)
def duration(path):
    with wave.open(str(path)) as w:return w.getnframes()/w.getframerate()
def stamp(n,fps):
    ms=round(n*1000/fps);h,ms=divmod(ms,3600000);m,ms=divmod(ms,60000);s,ms=divmod(ms,1000)
    return f'{h:02}:{m:02}:{s:02},{ms:03}'
def main():
    plan,v=load(sys.argv[1]);folder=pathlib.Path('output/audio');folder.mkdir(parents=True,exist_ok=True)
    voices=subprocess.check_output(['espeak-ng','--voices'],text=True)
    lang='cmn' if any(x.split()[1]=='cmn' for x in voices.splitlines()[1:] if len(x.split())>1) else 'zh'
    subs=[];files=[];metrics=[]
    for shot in v['timeline']:
        i=shot['id'];seconds=(shot['end']-shot['start']+1)/v['fps'];raw=folder/f'raw_{i:03}.wav';out=folder/f'shot_{i:03}.wav'
        if shot['narration'].strip():
            run('espeak-ng','-v',lang,'-s','155','-w',str(raw),'--',shot['narration'])
            d=duration(raw);ratio=max(1,d/max(.5,seconds-.12))
            if ratio>1.5:raise ValueError(f'Shot {i}: narration too long; shorten or extend shot')
            run('ffmpeg','-y','-v','error','-i',str(raw),'-af',f'atempo={ratio:.5f},apad,atrim=duration={seconds}', '-ar','48000','-ac','1','-c:a','pcm_s16le',str(out))
        else:
            ratio=1;d=0;run('ffmpeg','-y','-v','error','-f','lavfi','-i','anullsrc=r=48000:cl=mono','-t',str(seconds),'-c:a','pcm_s16le',str(out))
        assert abs(duration(out)-seconds)<.025
        files.append(out);metrics.append(dict(shot=i,speech_seconds=d,tempo=ratio,slot_seconds=seconds))
        if shot['caption'].strip():subs.append(f"{len(subs)+1}\n{stamp(shot['start']-1,v['fps'])} --> {stamp(shot['end'],v['fps'])}\n{shot['caption']}\n")
    dest=pathlib.Path('output/narration.wav')
    with wave.open(str(dest),'wb') as w:
        w.setparams((1,2,48000,0,'NONE','not compressed'))
        for file in files:
            with wave.open(str(file),'rb') as part:w.writeframes(part.readframes(part.getnframes()))
    assert abs(duration(dest)-v['seconds'])<.025
    pathlib.Path('output/subtitles.srt').write_text('\n'.join(subs),encoding='utf-8')
    pathlib.Path('output/audio_report.json').write_text(json.dumps(dict(voice=lang,seconds=duration(dest),shots=metrics),indent=2))
    print('AUDIO_OK',duration(dest))
if __name__=='__main__':main()
