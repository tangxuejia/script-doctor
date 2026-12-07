"""Local Ollama story director: schema-constrained generation, validated output, no cloud API key."""
import argparse,json,pathlib,urllib.request,urllib.error,sys
from episode_plan import validate
URL="http://127.0.0.1:11434/api/chat"
SHOT_FIELDS={"action":{"enum":["look","walk","idle"]},"camera":{"enum":["wide","medium","close"]},"seconds":{"type":"integer","minimum":1,"maximum":15},"caption":{"type":"string","maxLength":100},"narration":{"type":"string","maxLength":180}}
SCHEMA={"type":"object","additionalProperties":False,"required":["title","shots"],"properties":{"title":{"type":"string","minLength":1,"maxLength":120},"shots":{"type":"array","minItems":1,"maxItems":150,"items":{"type":"object","additionalProperties":False,"required":list(SHOT_FIELDS),"properties":SHOT_FIELDS}}}}
def request(payload):
    req=urllib.request.Request(URL,data=json.dumps(payload,ensure_ascii=False).encode(),headers={"Content-Type":"application/json"},method="POST")
    with urllib.request.urlopen(req,timeout=180) as r:
        raw=r.read(2*1024*1024+1)
    if len(raw)>2*1024*1024:raise ValueError("Model response too large")
    return json.loads(raw)["message"]["content"]
def generate(idea,seconds,model,fps=12,quality="preview",call=request):
    if not isinstance(idea,str) or not 1<=len(idea.strip())<=4000:raise ValueError("故事内容不能为空，最多4000字")
    if type(seconds) is not int or not 3<=seconds<=300:raise ValueError("目标时长必须在3—300秒")
    if not isinstance(model,str) or not model.strip() or len(model)>128:raise ValueError("必须指定本地已安装的模型")
    prompt=("你是儿童三维剧情导演。当前只有森林中的一只小鸭，可以转头、行走或停留。"
            "创作符合用户主题的连贯中文故事，必须有开端、发展、结尾。"
            "不允许虚构渲染器未支持的角色、道具或动作。单镜旁白尽量每秒不超过3个汉字，"
            "镜头时长必须是整数，全部镜头时长合计恰好为"+str(seconds)+"秒。"
            "仅输出符合以下JSON schema的对象："+json.dumps(SCHEMA,ensure_ascii=False))
    messages=[{"role":"system","content":prompt},{"role":"user","content":idea}]
    reason=""
    for attempt in range(3):
        raw=call({"model":model,"stream":False,"format":SCHEMA,"messages":messages,"options":{"temperature":0.3}})
        try:
            out=json.loads(raw)
            if not isinstance(out,dict) or set(out)!={"title","shots"}:raise ValueError("Unexpected top-level fields")
            if not isinstance(out["shots"],list) or any(not isinstance(s,dict) or set(s)!=set(SHOT_FIELDS) for s in out["shots"]):raise ValueError("Unexpected shot fields")
            p=dict(schema="story-studio/1",asset="mint-yellow-duckling",environment="mossy-forest",fps=fps,quality=quality,**out)
            v=validate(p)
            if v["seconds"]!=seconds:raise ValueError(f"Duration {v['seconds']} != {seconds}")
            return p,{"provider":"local-ollama","model":model,"attempts":attempt+1,"seconds":v["seconds"],"frames":v["frames"],"live_model":call is request}
        except (ValueError,TypeError,KeyError) as exc:
            reason=str(exc)
            messages=messages[:2]+[{"role":"assistant","content":str(raw)[:16000]},{"role":"user","content":"校验未通过："+reason+"。重新输出完整合法JSON，不解释。"}]
    raise ValueError("模型连续三次未通过校验："+reason)
def selftest():
    calls=[]
    def fixture(payload):
        calls.append(payload)
        return '{"title":"测试","shots":[{"action":"fly","camera":"medium","seconds":3,"caption":"发现","narration":"测试"}]}' if len(calls)==1 else '{"title":"发现森林","shots":[{"action":"look","camera":"medium","seconds":3,"caption":"发现","narration":"听听看。"}]}'
    p,r=generate("寻找声音",3,"mock",call=fixture)
    assert r["attempts"]==2 and not r["live_model"] and validate(p)["frames"]==36
    assert calls[0]["format"]==SCHEMA and len(calls[1]["messages"])==4
    try:generate("寻找声音",3,"mock",call=lambda _: "{}")
    except ValueError:pass
    else:raise AssertionError("Invalid model output accepted")
    print("DIRECTOR_MOCK_TEST_OK")
def main():
    ap=argparse.ArgumentParser();ap.add_argument("--selftest",action="store_true");ap.add_argument("--idea");ap.add_argument("--seconds",type=int,default=10);ap.add_argument("--model");ap.add_argument("--output",type=pathlib.Path,default=pathlib.Path("episode.generated.json"));a=ap.parse_args()
    if a.selftest:selftest();return
    if not a.model or not a.idea:ap.error("--model and --idea are required")
    try:p,r=generate(a.idea,a.seconds,a.model)
    except urllib.error.URLError as e:raise SystemExit("本机 Ollama 不可用，未生成剧本："+str(e))
    with a.output.open("x",encoding="utf-8") as f:json.dump(p,f,ensure_ascii=False,indent=2)
    print(json.dumps(r,ensure_ascii=False))
if __name__=="__main__":main()
