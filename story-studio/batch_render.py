"""Resumable local rendering, no automatic large cloud jobs."""
import argparse, hashlib, json, os, pathlib, re, struct, subprocess, sys
from episode_plan import load
HERE=pathlib.Path(__file__).resolve().parent
def sha(path):
    h=hashlib.sha256()
    with open(path,'rb') as f:
        for chunk in iter(lambda:f.read(1024*1024),b''):h.update(chunk)
    return h.hexdigest()
def ranges(n,chunk=120):
    if not 1<=chunk<=120:raise ValueError('Chunk must be 1..120 frames')
    return [(i,min(n,i+chunk-1)) for i in range(1,n+1,chunk)]
def framecheck(path,w,h):
    with path.open('rb') as f:b=f.read(24)
    return len(b)==24 and b[:8]==b'\x89PNG\r\n\x1a\n' and b[12:16]==b'IHDR' and struct.unpack('>II',b[16:24])==(w,h)
def run(*args,**kwargs):subprocess.run(args,check=True,**kwargs)
def checkvideo(path,v):
    p=json.loads(subprocess.check_output(['ffprobe','-v','error','-show_streams','-of','json',str(path)]))
    vid=next(x for x in p['streams'] if x['codec_type']=='video')
    aud=next(x for x in p['streams'] if x['codec_type']=='audio')
    assert int(vid['nb_frames'])==v['frames']
    assert [vid['width'],vid['height']]==v['resolution']
    assert abs(float(vid['duration'])-v['seconds'])<.05
    assert abs(float(aud['duration'])-v['seconds'])<.15
    run('ffmpeg','-v','error','-i',str(path),'-f','null','-')
    return dict(frames=int(vid['nb_frames']),seconds=float(vid['duration']),audio_seconds=float(aud['duration']),resolution=v['resolution'])
def main():
    ap=argparse.ArgumentParser();ap.add_argument('plan',type=pathlib.Path);ap.add_argument('--chunk',type=int,default=120)
    ap.add_argument('--execute',action='store_true');ap.add_argument('--assets-root',type=pathlib.Path,default=pathlib.Path.cwd());ap.add_argument('--work',type=pathlib.Path);ap.add_argument('--blender',default='blender');ap.add_argument('--samples',type=int,default=24)
    a=ap.parse_args();plan=a.plan.resolve();p,v=load(plan);chunks=ranges(v['frames'],a.chunk)
    summary=dict(title=p['title'],frames=v['frames'],seconds=v['seconds'],resolution=v['resolution'],fps=v['fps'],chunks=chunks)
    print(json.dumps(summary,ensure_ascii=False,indent=2))
    if not a.execute:return
    if not a.work:raise ValueError('--work required for execution; use a dedicated folder')
    if not 1<=a.samples<=256:raise ValueError('Invalid samples')
    root=a.assets_root.resolve();work=a.work.resolve();work.mkdir(parents=True,exist_ok=True)
    assets=root/'assets';asset_report=root/'output/scene_assets.json'
    if not assets.is_dir() or not asset_report.is_file():raise ValueError('Download and verify assets before running')
    if work==root:raise ValueError('Use a separate work folder')
    out=work/'output';frames=out/'frames';frames.mkdir(parents=True,exist_ok=True)
    # Fingerprint all local inputs to prevent mixing unrelated frame sequences.
    manifest=dict(plan=sha(plan),sources={n:sha(HERE/n) for n in ('render_episode.py','episode_plan.py','make_audio.py','batch_render.py')},assets={str(f.relative_to(assets)):sha(f) for f in sorted(assets.rglob('*')) if f.is_file()},asset_report=sha(asset_report),samples=a.samples,chunk=a.chunk)
    marker=work/'manifest.json'
    if marker.exists():
        if json.loads(marker.read_text())!=manifest:raise ValueError('Inputs changed; choose a new work directory')
    else:
        if any(frames.iterdir()):raise ValueError('Untracked existing frames')
        marker.write_text(json.dumps(manifest,indent=2))
    local_assets=work/'assets'
    if not local_assets.exists():local_assets.symlink_to(assets,target_is_directory=True)
    if local_assets.resolve()!=assets:raise ValueError('Wrong linked asset folder')
    (out/'scene_assets.json').write_bytes(asset_report.read_bytes())
    w,h=v['resolution']
    for start,end in chunks:
        names=[frames/f'frame_{i:04}.png' for i in range(start,end+1)]
        done=out/f'chunk_{start:04}_{end:04}.json'
        if done.exists() and all(x.is_file() and framecheck(x,w,h) for x in names):
            old=json.loads(done.read_text())
            if all(old.get(x.name)==sha(x) for x in names):continue
        for x in names:x.unlink(missing_ok=True)
        env=dict(os.environ,STORY_PLAN=str(plan),STORY_FRAME_START=str(start),STORY_FRAME_END=str(end),STORY_SAMPLES=str(a.samples))
        run(a.blender,'-b','--python-exit-code','1','--python',str(HERE/'render_episode.py'),cwd=work,env=env)
        if not all(x.is_file() and framecheck(x,w,h) for x in names):raise ValueError('Missing/invalid rendered frames')
        done.write_text(json.dumps({x.name:sha(x) for x in names},indent=2))
    expected={f'frame_{i:04}.png' for i in range(1,v['frames']+1)}
    if {x.name for x in frames.glob('*.png')}!=expected:raise ValueError('Unexpected frame set')
    run(sys.executable,str(HERE/'make_audio.py'),str(plan),cwd=work)
    video=out/'episode.mp4'
    run('ffmpeg','-y','-v','error','-framerate',str(v['fps']),'-i',str(frames/'frame_%04d.png'),'-i',str(out/'narration.wav'),'-c:v','libx264','-pix_fmt','yuv420p','-c:a','aac','-movflags','+faststart',str(video))
    result=checkvideo(video,v);(out/'batch_audit.json').write_text(json.dumps(result,indent=2));print('BATCH_OK',result)
if __name__=='__main__':main()
