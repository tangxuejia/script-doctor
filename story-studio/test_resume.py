"""Integration test with generated PNG fixtures: tests orchestration, not Blender art quality."""
import pathlib,tempfile,json,sys,subprocess,os,shutil
from episode_plan import load
HERE=pathlib.Path(__file__).resolve().parent
def test():
    with tempfile.TemporaryDirectory(prefix='story-resume-') as d:
        root=pathlib.Path(d);asset=root/'asset_root';(asset/'assets').mkdir(parents=True);(asset/'output').mkdir()
        (asset/'assets'/'fixture.txt').write_text('synthetic fixture, no production asset')
        (asset/'output'/'scene_assets.json').write_text('{"assets":[]}')
        plan=root/'plan.json'
        plan.write_text(json.dumps(dict(schema='story-studio/1',title='Resume test',asset='mint-yellow-duckling',environment='mossy-forest',fps=12,quality='preview',shots=[dict(action='idle',camera='medium',seconds=3,caption='',narration='')])))
        mock=root/'mock_blender'
        mock.write_text("""#!/usr/bin/env python3
import os, pathlib, struct, zlib
a=int(os.environ['STORY_FRAME_START']);b=int(os.environ['STORY_FRAME_END'])
with open('render_calls.txt','a') as f:f.write(f'{a}-{b}\\n')
p=pathlib.Path('output/frames');p.mkdir(parents=True,exist_ok=True)
def chunk(t,v):return struct.pack('>I',len(v))+t+v+struct.pack('>I',zlib.crc32(t+v)&0xffffffff)
for i in range(a,b+1):
    row=b'\\x00'+bytes([i%256,90,120])*360
    png=b'\\x89PNG\\r\\n\\x1a\\n'+chunk(b'IHDR',struct.pack('>IIBBBBB',360,640,8,2,0,0,0))+chunk(b'IDAT',zlib.compress(row*640))+chunk(b'IEND',b'')
    (p/f'frame_{i:04}.png').write_bytes(png)
""")
        mock.chmod(0o755)
        work=root/'work'
        cmd=[sys.executable,str(HERE/'batch_render.py'),str(plan),'--execute','--work',str(work),'--assets-root',str(asset),'--blender',str(mock),'--chunk','12','--samples','1']
        def run():subprocess.run(cmd,check=True)
        def calls():return (work/'render_calls.txt').read_text().splitlines()
        run();assert calls()==['1-12','13-24','25-36'],calls()
        run();assert calls()==['1-12','13-24','25-36'],calls()
        (work/'output'/'frames'/'frame_0014.png').write_bytes(b'corrupt')
        run();assert calls()==['1-12','13-24','25-36','13-24'],calls()
        audit=json.loads((work/'output'/'batch_audit.json').read_text())
        assert audit['frames']==36 and audit['seconds']==3 and audit['resolution']==[360,640]
        (asset/'assets'/'fixture.txt').write_text('changed')
        p=subprocess.run(cmd,capture_output=True,text=True)
        assert p.returncode!=0 and 'Inputs changed' in p.stderr
        report=dict(scope='synthetic renderer fixtures only; actual FFmpeg encoding and decode',initial_chunks=3,resume_extra_chunks=0,repair_extra_chunks=1,asset_change_rejected=True,video=audit)
        pathlib.Path('resume-test.json').write_text(json.dumps(report,indent=2));print('RESUME_INTEGRATION_OK',report)
if __name__=='__main__':test()
