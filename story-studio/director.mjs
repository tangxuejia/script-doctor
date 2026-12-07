function validatePlan(p){
 if(!p||p.schema!=="story-studio/1"||typeof p.title!=="string"||!p.title.trim()||p.title.length>120||!Array.isArray(p.shots)||p.shots.length<1||p.shots.length>150)throw Error("剧本结构不正确");
 if(p.asset!=="mint-yellow-duckling"||p.environment!=="mossy-forest")throw Error("角色或场景未通过当前资产清单");
 if(![12,24,30].includes(p.fps)||!["preview","hd"].includes(p.quality))throw Error("帧率或质量设置不支持");
 const allowed=["look","walk","idle"],cameras=["wide","medium","close"];
 let seconds=0,frames=0;const timeline=[];
 p.shots.forEach((s,i)=>{
  if(!s||!allowed.includes(s.action)||!cameras.includes(s.camera)||!Number.isInteger(s.seconds)||s.seconds<1||s.seconds>15||typeof s.caption!=="string"||s.caption.length>100||typeof s.narration!=="string"||s.narration.length>180)throw Error("分镜 "+(i+1)+" 存在不支持的动作、镜头、时长或台词");
  let n=s.seconds*p.fps;timeline.push({id:i+1,start:frames+1,end:frames+n,action:s.action,camera:s.camera,caption:s.caption,narration:s.narration});frames+=n;seconds+=s.seconds;
 });
 if(seconds>300)throw Error("单集最长300秒");
 return {seconds,frames,timeline,segments:timeline.map(s=>({shot:s.id,start:s.start,end:s.end})),resolution:p.quality==="hd"?[1080,1920]:[360,640],fps:p.fps};
}
function makeDemo(seconds=10){
 if(!Number.isInteger(seconds)||seconds<3||seconds>300)throw Error("时长需为3到300秒");
 const shots=[];let left=seconds,i=0;
 const patterns=[["look","medium","小鸭听见森林中的声音。","小鸭停下脚步，仔细听。"],["walk","wide","小鸭小心地向前走。","它沿着林间小路向前走。"],["idle","close","小鸭停下来观察周围。","小鸭安心地停下来。"]];
 while(left){const n=Math.min(left,seconds<=10?[3,4,3][i%3]:10),[action,camera,caption,narration]=patterns[i%3];shots.push({action,camera,seconds:n,caption,narration});left-=n;i++}
 return {schema:"story-studio/1",title:"森林里的小鸭",asset:"mint-yellow-duckling",environment:"mossy-forest",fps:12,quality:"preview",shots};
}
function promptFor(title,seconds){
 return "为下列故事输出纯 JSON，不要 Markdown。故事："+title+"。总时长："+seconds+" 秒。schema 固定 story-studio/1，asset 固定 mint-yellow-duckling，environment 固定 mossy-forest，fps 12，quality preview。title 为标题，shots 为数组，每镜字段 action (look/walk/idle), camera (wide/medium/close), seconds (1-15 的整数), caption (100字内), narration (180字内)。镜头秒数总和必须等于目标时长。仅使用支持的角色、场景、动作；不能表现的剧情写在旁白，不要伪造新动作。参考结构："+JSON.stringify(makeDemo(3));
}
export {validatePlan,makeDemo,promptFor};
