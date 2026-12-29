"use strict";
const github=(()=>{const module={exports:{}};
"use strict";
const {execFile} = require("node:child_process");
const {existsSync} = require("node:fs");
const {promisify} = require("node:util");
const run = promisify(execFile);
const repos = ["tta-mammo", "genesis-agent"];
const shaPattern = /^[a-f0-9]{40}$/i;
const extensions = /\.(png|jpe?g|gif|webp)$/i;
function parseLink(input) {
  const text = input.trim();
  const url = new URL(text);
  const raw = url.hostname === "raw.githubusercontent.com";
  if (url.protocol !== 'https:' || (url.hostname !== "github.com" && !raw) ||
      url.username || url.password || url.port || /[\\\x00-\x1f]/.test(text))
    throw Error("Copy a GitHub file link, preferably a permalink.");
  const [owner, repo, ...parts] = decodeURIComponent(url.pathname.slice(1)).split("/");
  if (owner !== "white-richard" || !repos.includes(repo))
    throw Error("This command is limited to white-richard/tta-mammo and white-richard/genesis-agent.");
  if (!raw && !["blob","raw"].includes(parts.shift()))
    throw Error("Open the file on GitHub and copy its URL.");
  if (parts[0] === "refs" && parts[1] === "heads") parts.splice(0,2);
  if (parts.length < 2 || parts.some(p=>!p || p==="." || p===".." || /[\\\x00-\x1f]/.test(p)))
    throw Error("Missing or unsupported GitHub path.");
  const hash = /^#[A-Za-z0-9_.:-]+$/.test(url.hash) ? url.hash : "";
  return {repo, parts, hash};
}
const encode = s=>encodeURIComponent(s).replace(/[()!']/g,c=>'%'+c.charCodeAt(0).toString(16));
const encodePath = parts=>parts.map(encode).join("/");
async function api(repo, endpoint, jq) {
  const gh = ["/opt/homebrew/bin/gh","/usr/local/bin/gh","/usr/bin/gh"].find(existsSync);
  if (!gh) throw Error("GitHub CLI is missing on this computer.");
  const args = ["api","--hostname","github.com","--method","GET",
    "repos/white-richard/"+repo+"/"+endpoint];
  if (jq) args.push("--jq",jq);
  try {
    const {stdout} = await run(gh,args,{env:{...process.env,GH_PROMPT_DISABLED:"1",GH_NO_UPDATE_NOTIFIER:"1"},
        maxBuffer:22*1024*1024,timeout:30000,encoding:"utf8"});
    return JSON.parse(stdout);
  } catch (e) {
    if (/HTTP 404/.test(e.stderr||"")) throw Error("File or branch not found. Check the revision and private repo access.");
    if (/HTTP 401|auth login/.test(e.stderr||"")) throw Error("Sign in with gh auth login on this Mac.");
    throw Error("GitHub request failed. Check connectivity, gh auth status, and file size.");
  }
}
async function resolve(text) {
  const {repo,parts,hash} = parseLink(text);
  let sha, skip=1;
  if (shaPattern.test(parts[0])) sha=parts[0];
  else {
    const branches = await api(repo,"git/matching-refs/heads/"+encode(parts[0]),
      '[.[] | {name:(.ref | sub("^refs/heads/";"")), sha:.object.sha}]');
    const branch = branches.filter(b=>parts.join("/").startsWith(b.name+"/"))
        .sort((a,b)=>b.name.length-a.name.length)[0];
    if (branch) { sha=branch.sha; skip=branch.name.split("/").length; }
    else sha=(await api(repo,"commits/"+encode(parts[0]),"{sha}")).sha;
  }
  if (!shaPattern.test(sha)) throw Error("Cannot determine the exact GitHub revision.");
  return {repo,sha,parts:parts.slice(skip),hash};
}
const link = ref=>"https://github.com/white-richard/"+ref.repo+"/blob/"+ref.sha+"/"+encodePath(ref.parts)+ref.hash;
const label = s=>s.replace(/[\[\]\\*_\x60<>|]/g,c=>"\\"+c);
function citation(ref) {
  const path=ref.parts.slice(-2).join("/");
  const lines=/^#L/.test(ref.hash)?" "+ref.hash.slice(1):"";
  return "["+label(path+lines)+"]("+link(ref)+")";
}
async function readFile(ref) {
  const file=await api(ref.repo,"contents/"+encodePath(ref.parts)+"?ref="+ref.sha,
    "{type,sha,size,encoding,content}");
  if (file.type!=="file" || !shaPattern.test(file.sha)) throw Error("Expected a regular file.");
  let data;
  if (file.encoding==="base64") data=Buffer.from(file.content,"base64");
  else if(file.size<=12*1024*1024) {
    const blob=await api(ref.repo,"git/blobs/"+file.sha,"{content}");
    data=Buffer.from(blob.content,"base64");
  }
  if (!data || data.length!==file.size) throw Error("Could not import the file. Limit is 12 MB.");
  return {data,id:file.sha};
}
function figures(ref, md) {
  const found=new Map();
  for (const [,caption,src] of md.matchAll(/!\[([^\]]*)\]\(([^)\n]+)\)/g)) {
    let path;
    try {path=decodeURIComponent(src.trim().replace(/^<|>$/g,""));}catch{continue;}
    if (!extensions.test(path)||/[:\\?#\x00-\x1f]/.test(path)) continue;
    const parts=path.startsWith("/")?[]:ref.parts.slice(0,-1);
    for(const p of path.split("/")) {
      if (p==="..") parts.pop();
      else if (p && p!==".") parts.push(p);
    }
    if(parts.length) found.set(path,{name:(caption?caption+" · ":"")+path,ref:{...ref,parts,hash:""}});
  }
  return [...found.values()];
}
async function imageFile(ref) {
  const ext=ref.parts.at(-1).match(extensions)?.[1].toLowerCase();
  if(!ext) throw Error("Use a PNG, JPEG, GIF or WebP link.");
  const {data,id}=await readFile(ref);
  const hex=data.subarray(0,12).toString("hex");
  if(!(ext==="png" && hex.startsWith("89504e470d0a1a0a") ||
    /^jpe?g$/.test(ext) && hex.startsWith("ffd8ff") ||
    ext==="gif" && hex.startsWith("47494638") ||
    ext==="webp" && hex.startsWith("52494646") && hex.endsWith("57454250")))
    throw Error("This isn't a supported image. Git LFS pointers cannot be embedded.");
  const stem=ref.parts.at(-1).replace(extensions,"").replace(/[^a-z0-9_-]/gi,"-").slice(0,48);
  const path="Attachments/"+ref.repo+"-"+stem+"-"+id.slice(0,14)+"."+ext;
  const markdown="![["+path+"]]\n*Source · ["+ref.repo+" · "+label(ref.parts.at(-1))+" · "+ref.sha.slice(0,7)+"]("+link(ref)+")*";
  return {path,data,markdown};
}
module.exports={parseLink,resolve,citation,figures,readFile,imageFile,extensions,link};

return module.exports;})();
const {Plugin, SuggestModal, Notice, MarkdownView}=require('obsidian');
const cleanError=e=>new Notice(e instanceof TypeError?"Copy a GitHub file URL first.":e.message,7000);

function choose(app, prompt, options) {
  return new Promise(resolve=>{
    class Picker extends SuggestModal {
      getSuggestions(q) {return options.filter(x=>x.name.toLowerCase().includes(q.toLowerCase()));}
      renderSuggestion(x,el) {el.setText(x.name);}
      onChooseSuggestion(x) {resolve(x);}
      onClose() {setTimeout(()=>resolve(null),0);}
    }
    const modal=new Picker(app);
    modal.setPlaceholder(prompt);
    modal.open();
  });
}

module.exports=class ResearchLinks extends Plugin {
  onload(){
    this.addCommand({id:"paste-github",name:"Paste GitHub figure or file link",
      editorCallback:(editor,view)=>this.paste(editor,view).catch(cleanError)});
  }
  async paste(editor,view) {
    const file=view.file;
    const before=editor.getValue(), from=editor.getCursor('from'), to=editor.getCursor('to');
    const url=await navigator.clipboard.readText();
    if(!/^https:\/\//i.test(url.trim())) throw Error("Copy a GitHub file URL first.");
    const msg=new Notice("Reading the file revision on GitHub…",0);
    try {
      let ref=await github.resolve(url);
      const last=ref.parts.at(-1);
      if (/\.md$/i.test(last) && !ref.hash) {
        const page=await github.readFile(ref);
        const options=github.figures(ref,page.data.toString("utf8"));
        if(options.length) {
          msg.hide();
          const pick=await choose(this.app,"Link the file or choose a figure",
              [{name:"Link to "+last,ref},...options]);
          if(!pick) return;
          ref=pick.ref;
        }
      }
      const isImage=github.extensions.test(ref.parts.at(-1));
      if(isImage && ref.repo==="genesis-agent" && ref.parts.slice(0,2).join("/")==="data/runs")
        throw Error("This figure lives in a DVC run. Use a Git-tracked figure or drag a local copy into the note.");
      const image=isImage?await github.imageFile(ref):null;
      const here=()=>file && this.app.workspace.getActiveViewOfType(MarkdownView)?.file===file &&
        view.file===file && editor.getValue()===before;
      if(!here()) throw Error("The note changed. Run the command again at the desired position.");
      let text=github.citation(ref);
      if(image){
        const v=this.app.vault;
        if(!v.getAbstractFileByPath("Attachments")) await v.createFolder("Attachments");
        const existing=v.getAbstractFileByPath(image.path);
        if(!existing) await v.createBinary(image.path,Uint8Array.from(image.data).buffer);
        else if(!Buffer.from(await v.readBinary(existing)).equals(image.data))
          throw Error("A different file already exists at the attachment path. Nothing was overwritten.");
        const left=editor.getLine(from.line).slice(0,from.ch);
        text=(left.trim()?"\n\n":"")+image.markdown+"\n\n";
      }
      if(!here()) throw Error("The note changed. Run the command again.");
      editor.replaceRange(text,from,to);
      const cursor=editor.offsetToPos(editor.posToOffset(from)+text.length);
      editor.setCursor(cursor);
      editor.focus();
      new Notice(image?"Figure saved in Attachments. The source links to its revision.":"GitHub revision link inserted.");
    } finally {msg.hide();}
  }
};
