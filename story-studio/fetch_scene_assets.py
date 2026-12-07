"""Fetch bounded, licensed Poly Haven glTF scene assets. Powered by Poly Haven."""
import hashlib,json,pathlib,urllib.request,urllib.parse,sys
ROOT=pathlib.Path('assets/scene')
UA='StoryStudio-RenderTest/1.0 (GitHub project)'
MAX_TOTAL=65*1024*1024
total=0
def request(url,limit,hosts):
    global total
    if urllib.parse.urlsplit(url).scheme!='https' or urllib.parse.urlsplit(url).hostname not in hosts:
        raise ValueError('Unapproved asset host')
    with urllib.request.urlopen(urllib.request.Request(url,headers={'User-Agent':UA}),timeout=45) as r:
        if urllib.parse.urlsplit(r.geturl()).hostname not in hosts:raise ValueError('Unapproved redirect')
        b=r.read(limit+1)
    if len(b)>limit or total+len(b)>MAX_TOTAL:raise ValueError('Asset budget exceeded')
    total+=len(b);return b
def file(url,path,info=None):
    b=request(url,MAX_TOTAL-total,{'dl.polyhaven.org','cdn.polyhaven.com'})
    if info and info.get('md5') and hashlib.md5(b).hexdigest()!=info['md5']:raise ValueError('MD5 mismatch')
    path.parent.mkdir(parents=True,exist_ok=True);path.write_bytes(b)
    return dict(file=str(path),bytes=len(b),sha256=hashlib.sha256(b).hexdigest())
def fetch(asset):
    meta=json.loads(request('https://api.polyhaven.com/files/'+asset,1024*1024,{'api.polyhaven.com'}))
    res=meta['gltf'];level='1k' if '1k' in res else '2k'
    entry=res[level]['gltf'];url=entry['url'];folder=ROOT/asset
    name='model.gltf';main=folder/name
    records=[file(url,main,entry)]
    doc=json.loads(main.read_text()); assert doc['asset']['version'].startswith('2')
    included=entry.get('include',entry.get('includes',{})) or {}
    seen=set()
    for part in doc.get('buffers',[])+doc.get('images',[]):
        uri=part.get('uri','')
        if not uri or uri.startswith('data:') or uri in seen:continue
        seen.add(uri)
        rel=pathlib.PurePosixPath(urllib.parse.unquote(uri))
        if rel.is_absolute() or '..' in rel.parts or '\\' in str(rel) or urllib.parse.urlsplit(uri).scheme:raise ValueError('Unsafe glTF reference')
        info=included.get(uri,included.get(str(rel),{}))
        if not isinstance(info,dict):info={}
        records.append(file(info.get('url',urllib.parse.urljoin(url,uri)),folder.joinpath(*rel.parts),info))
    return dict(asset=asset,license='CC0',source='https://polyhaven.com/a/'+asset,gltf=str(main),files=records)
if __name__=='__main__':
    ROOT.mkdir(parents=True,exist_ok=True)
    report={'credit':'Powered by Poly Haven','assets':[fetch(a) for a in ('rock_moss_set_01','moss_01')]}
    pathlib.Path('output').mkdir(exist_ok=True)
    pathlib.Path('output/scene_assets.json').write_text(json.dumps(report,indent=2))
    print('SCENE_ASSETS_OK',total)
