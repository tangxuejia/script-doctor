"""Neural narration experiment: reuse prior rendered images, fail on speech overflow."""
import pathlib,json,subprocess,sys,wave
import numpy as np
import soundfile as sf
import torch
from kokoro import KPipeline
from episode_plan import load
from make_audio import stamp
def run(*a):subprocess.run(a,check=True)
def main():
    p,v=load(sys.argv[1])
    torch.set_num_threads(4)
    pipeline=KPipeline(lang_code='z',repo_id='hexgrad/Kokoro-82M',device='cpu')
    voice='zf_xiaoxiao'
    out=pathlib.Path('output');out.mkdir(exist_ok=True)
    chunks=[];report=[];subs=[]
    for shot in v['timeline']:
        i=shot['id'];slot=(shot['end']-shot['start']+1)/v['fps']
        words=shot['narration'].strip()
        pieces=[np.asarray(audio,dtype=np.float32) for _,_,audio in pipeline(words,voice=voice,speed=1.0) if audio is not None] if words else []
        if words and not pieces:raise ValueError('No speech generated')
        raw=np.concatenate(pieces) if pieces else np.zeros(1,dtype=np.float32)
        assert np.isfinite(raw).all()
        peak=float(np.max(np.abs(raw)))
        if words and peak<.001:raise ValueError('Silent narration')
        if peak>.90:raw*=.90/peak
        seconds=len(raw)/24000
        ratio=max(1,seconds/max(.25,slot-.15))
        if ratio>1.35:raise ValueError(f'Shot {i} too long: {seconds:.2f}s for {slot:.2f}s')
        a=out/f'raw_{i:03}.wav';b=out/f'slot_{i:03}.wav';sf.write(a,raw,24000,subtype='PCM_16')
        run('ffmpeg','-y','-v','error','-i',str(a),'-af',f'atempo={ratio:.6f},apad,atrim=duration={slot}', '-ar','48000','-ac','1','-c:a','pcm_s16le',str(b))
        with wave.open(str(b)) as w:
            assert w.getnframes()==round(slot*48000)
            chunks.append(w.readframes(w.getnframes()))
        report.append(dict(shot=i,text=words,raw_seconds=seconds,tempo=ratio,slot_seconds=slot,peak=peak))
        if shot['caption'].strip():subs.append(f"{len(subs)+1}\n{stamp(shot['start']-1,v['fps'])} --> {stamp(shot['end'],v['fps'])}\n{shot['caption']}\n")
    with wave.open(str(out/'neural_narration.wav'),'wb') as w:
        w.setparams((1,2,48000,0,'NONE','not compressed'))
        for b in chunks:w.writeframes(b)
    (out/'subtitles.srt').write_text('\n'.join(subs),encoding='utf8')
    (out/'neural_audit.json').write_text(json.dumps(dict(model='hexgrad/Kokoro-82M',license='Apache-2.0',voice=voice,device='cpu',seconds=v['seconds'],shots=report,subjective_quality='not yet approved'),ensure_ascii=False,indent=2))
    print('NEURAL_AUDIO_OK',v['seconds'])
if __name__=='__main__':main()
