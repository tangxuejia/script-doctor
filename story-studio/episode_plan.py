"""Validated renderer contract. No credentials or arbitrary executable script inputs."""
import json, pathlib, sys

def validate(p):
    if not isinstance(p,dict) or p.get("schema")!="story-studio/1":
        raise ValueError("Unsupported schema")
    if not isinstance(p.get("title"),str) or not 1<=len(p["title"].strip())<=120:
        raise ValueError("Invalid title")
    if p.get("asset")!="mint-yellow-duckling" or p.get("environment")!="mossy-forest":
        raise ValueError("Unapproved asset or environment")
    fps=p.get("fps")
    if type(fps) is not int or fps not in (12,24,30) or p.get("quality") not in ("preview","hd"):
        raise ValueError("Unsupported render profile")
    shots=p.get("shots")
    if not isinstance(shots,list) or not 1<=len(shots)<=150:
        raise ValueError("Invalid shot count")
    pos=0; timeline=[]
    for i,s in enumerate(shots,1):
        if not isinstance(s,dict) or s.get("action") not in ("look","walk","idle") or s.get("camera") not in ("wide","medium","close"):
            raise ValueError(f"Unsupported action/camera, shot {i}")
        n=s.get("seconds")
        if type(n) is not int or not 1<=n<=15:
            raise ValueError(f"Invalid duration, shot {i}")
        for k,maxlen in (("caption",100),("narration",180)):
            if not isinstance(s.get(k),str) or len(s[k])>maxlen:
                raise ValueError(f"Invalid {k}, shot {i}")
        timeline.append(dict(id=i,start=pos+1,end=pos+n*fps,action=s["action"],camera=s["camera"],caption=s["caption"],narration=s["narration"]))
        pos+=n*fps
    if pos>300*fps: raise ValueError("Episode exceeds 300 seconds")
    return dict(frames=pos,seconds=pos//fps,fps=fps,resolution=[1080,1920] if p["quality"]=="hd" else [360,640],timeline=timeline)

def load(path):
    p=json.loads(pathlib.Path(path).read_text(encoding="utf-8"))
    return p,validate(p)

def selftest():
    import copy
    p=json.loads(pathlib.Path(__file__).with_name("episode.example.json").read_text())
    assert validate(p)["frames"]==120
    for n in (180,300):
        q=copy.deepcopy(p);q["shots"]=[dict(p["shots"][0],seconds=10) for _ in range(n//10)]
        v=validate(q);assert v["seconds"]==n and v["frames"]==n*12
        assert all(a["end"]+1==b["start"] for a,b in zip(v["timeline"],v["timeline"][1:]))
    for k,v in (("fps",0),("asset","unapproved"),("quality","unknown")):
        q=dict(p,**{k:v})
        try: validate(q)
        except ValueError: pass
        else: raise AssertionError("Rejected input accepted")
    for k,v in (("action","fly"),("seconds",0),("camera","arbitrary")):
        q=copy.deepcopy(p);q["shots"][0][k]=v
        try:validate(q)
        except ValueError:pass
        else:raise AssertionError("Rejected shot accepted")
    print("PLAN_TEST_OK")

if __name__=="__main__":
    if len(sys.argv)==1: selftest()
    else: print(json.dumps(load(sys.argv[1])[1],ensure_ascii=False,indent=2))
