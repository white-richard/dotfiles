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
const meetings=(()=>{const module={exports:{}};
const MONTHS = 'January February March April May June July August September October November December'.split(' ');
const COMMENT = /%%[\s\S]*?(?:%%|$)/g;

function dateKey(label) {
  let match = /^(\d{4})-(\d{2})-(\d{2})$/.exec(label);
  let year, month, day;
  if (match) {
    [, year, month, day] = match;
  } else if ((match = /^(\d{1,2})\.(\d{1,2})\.(\d{4})$/.exec(label))) {
    [, month, day, year] = match;
  } else if ((match = /^(\w+) (\d{1,2}), (\d{4})$/.exec(label))) {
    [, month, day, year] = match;
    month = String(MONTHS.indexOf(month) + 1);
  } else {
    return;
  }

  const key = `${year}-${month.padStart(2, '0')}-${day.padStart(2, '0')}`;
  const parsed = new Date(`${key}T00:00:00Z`);
  if (!Number.isNaN(parsed.getTime()) && parsed.toISOString().slice(0, 10) === key) return key;
}

function scan(text) {
  const parts = text.split(/(\r?\n)/);
  let start = 0;
  if (/^\uFEFF?---[ \t]*$/.test(parts[0])) {
    start = parts.findIndex((part, index) => index > 0 && /^(?:---|\.\.\.)[ \t]*$/.test(part));
    if (start < 0) throw new Error('Unclosed YAML frontmatter');
    start = start / 2 + 1;
  }

  const lines = parts.slice(start * 2).join('')
    .replace(COMMENT, comment => comment.replace(/[^\r\n]/g, ' ')).split(/\r?\n/);
  const headings = [];
  let fence;
  for (const [index, content] of lines.entries()) {
    const marker = /^ {0,3}(`{3,}|~{3,})(.*)$/.exec(content);
    if (fence) {
      if (marker && marker[1][0] === fence[0] && marker[1].length >= fence.length && !marker[2].trim()) {
        fence = undefined;
      }
      continue;
    }
    if (marker) {
      fence = marker[1];
      continue;
    }

    const heading = /^ {0,3}(#{1,3})(?:[ \t]+(.*)|$)/.exec(content);
    if (heading) {
      const label = (heading[2] || '').replace(/(?:^|[ \t]+)#+[ \t]*$/, '').trim();
      headings.push({ line: start + index, level: heading[1].length, label });
    }
  }

  if (fence) throw new Error('Close the unfinished code block in your meeting document first.');
  if ((text.match(/%%/g) || []).length % 2) throw new Error('Close the unfinished %% comment in your meeting document first.');
  const actions = headings.findIndex(({ level, label }) => level === 2 && label === 'Meeting actions');
  if (actions < 0) throw new Error('Missing Meeting actions heading');
  const entries = headings.slice(actions + 1).flatMap((heading, index) => {
    const key = heading.level === 2 && dateKey(heading.label);
    return key ? [{ ...heading, key, index: actions + 1 + index }] : [];
  });
  if (!entries.length) throw new Error('Missing dated meeting update');
  return { parts, headings, entries };
}

function prepend(text, date) {
  if (typeof date !== 'string' || dateKey(date) !== date) {
    throw new Error('Expected a valid YYYY-MM-DD date');
  }
  const { parts, headings, entries } = scan(text);
  const existing = entries.find(({ key }) => key === date);
  if (existing) {
    const next = headings[existing.index + 1];
    const question = next?.level === 3 && next.label === 'Question';
    const prompt = question && /^[ \t]*%%.*%%[ \t]*$/.test(parts[(next.line + 1) * 2] || '');
    const line = question ? next.line + (prompt ? 2 : 1) : existing.line + 1;
    return { text, line: Math.min(line, Math.floor(parts.length / 2)) };
  }

  const { line } = entries[0];
  const eol = parts[line * 2 + 1] || parts[line * 2 - 1] || '\n';
  const entry = [
    `## ${date}`,
    '',
    '%% One sentence. What should your advisor remember from this week? %%',
    '',
    '### Question',
    '%% What did we leave unresolved? Give just enough context for this comparison. %%',
    '',
    '### Evidence',
    '%% Add the figure, explain what to look at, then say what changed in your thinking. %%',
    '',
    '### Discussion',
    '%% What is still uncertain? Where would your advisor’s input help? %%',
    '',
    '',
  ].join(eol);
  const offset = parts.slice(0, line * 2).join('').length;
  return { text: text.slice(0, offset) + entry + text.slice(offset), line: line + 6 };
}

function latest(text) {
  const { parts, headings, entries } = scan(text);
  const first = entries[0];
  const next = headings.slice(first.index + 1).find(({ level }) => level <= 2);
  const body = parts.slice((first.line + 1) * 2, next && next.line * 2).join('');
  return { date: first.label, body: body.replace(COMMENT, '').trim() };
}

module.exports = { prepend, latest };

return module.exports;})();
const advisorPDF=(()=>{const module={exports:{}};
// The PDF renderer receives only the chosen section. The compiler can read only files in the temporary directory.
const fs=require('node:fs/promises');
const os=require('node:os'), path=require('node:path');
const run=require('node:util').promisify(require('node:child_process').execFile);
async function render(app, source, project, section, folder=path.join(os.homedir(),'Downloads')) {
  const {body,date}=section;
  if(!body.replace(/^#{1,6}\s.*$/gm,'').trim()) throw Error("Add some content to this update before exporting.");
  const title=project+" — Advisor update — "+date;
  const tmp=await fs.mkdtemp(path.join(os.tmpdir(),"research-pdf-"));
  try {
    const md=path.join(tmp,"section.md"), page=path.join(tmp,"update.typ"), out=path.join(tmp,"out.pdf");
    // Convert local Obsidian embeds and Markdown images. Never load an external image or another note.
    const images=[];
    const text=body.replace(/!\[\[([^\]\n]+)\]\]|!\[[^\]\n]*\]\(([^)\n]+)\)/g,(_,wiki,link)=>{
      const file=wiki?wiki.split('|')[0]:decodeURIComponent(link.trim().replace(/^<|>$/g,''));
      return '![](figure'+(images.push(file)-1)+')';
    });
    await fs.writeFile(md,text);
    let {stdout:content}=await run('/opt/homebrew/bin/pandoc',
      ['--sandbox','--from=gfm-raw_html+hard_line_breaks-gfm_auto_identifiers','--to=typst','--wrap=none',md],
      {timeout:15000,maxBuffer:4*1024*1024});
    for(const [i,name] of images.entries()){
      const file=app.metadataCache.getFirstLinkpathDest(name,source);
      if(!file || !/^(png|gif|webp|jpe?g)$/i.test(file.extension))
        throw Error("Use a local image for the PDF. Check the embed for "+name.slice(0,100));
      const data=Buffer.from(await app.vault.readBinary(file));
      const filename='figure'+i+'.'+file.extension.toLowerCase();
      await fs.writeFile(path.join(tmp,filename),data);
      content=content.replaceAll('image("figure'+i+'")','image("'+filename+'")');
    }
    const style=`
      #set page(paper:"us-letter", margin:(x:0.78in,y:0.75in))
      #set text(font:"Helvetica Neue", size:11pt,fill:rgb("#203342"))
      #set par(leading:0.72em,spacing:0.85em)
      #set image(width: 100%)
      #set table(inset: 5pt,stroke:0.35pt+rgb("#bbcdce"))
      #show heading: set text(size:13pt,fill:rgb("#116660"),weight:"bold")
      #show heading: set block(above:1.4em,below:0.55em)
      #show link: set text(fill:rgb("#116660"))
      #show emph: set text(size:9pt)
      #text(size:20pt,weight:"bold")[${title}]
      #line(length:100%,stroke:1.6pt+rgb("#18716e"))
    `;
    await fs.writeFile(page,style+"\n"+content);
    await run('/opt/homebrew/bin/typst',['compile','--root',tmp,page,out],{cwd:tmp,timeout:20000});
    const pdf=await fs.readFile(out);
    if(pdf.subarray(0,5).toString()!=='%PDF-') throw Error("No PDF produced.");
    const base=title.replace(/[^A-Za-z0-9 ,.—-]/g,'-');
    for(let n=1;;n++) {
      const dest=path.join(folder,base+(n===1?'':' ('+n+')')+'.pdf');
      try {await fs.writeFile(dest,pdf,{flag:'wx',mode:0o600});return dest;}
      catch(e){if(e.code!=='EEXIST') throw e;}
    }
  } catch(e) {
    if(e.code==='ENOENT') throw Error("Check that Homebrew Pandoc, Typst and your Downloads folder are available on this Mac.");
    if(e.cmd) throw Error("Could not render this update. Check the Markdown and embedded images.");
    throw e;
  } finally {
    await fs.rm(tmp,{recursive:true,force:true,maxRetries:3,retryDelay:100});
  }
}
module.exports={render};

return module.exports;})();
const {Plugin, SuggestModal, Notice, MarkdownView, moment}=require('obsidian');
const projects={"TTA":"TTA Research","Genesis":"Genesis"};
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

const docName=p=>p+" Doc Continuously Updated.md";
function projectOf(file) {
  return Object.keys(projects).find(p=>file?.path===docName(p));
}

module.exports=class ResearchLinks extends Plugin {
  onload(){
    this.addCommand({id:"paste-github",name:"Paste GitHub figure or file link",
      editorCallback:(editor,view)=>this.paste(editor,view).catch(cleanError)});
    this.addCommand({id:"new-advisor-update",name:"New advisor update",
      callback:()=>this.update().catch(cleanError)});
    this.addCommand({id:"export-advisor-update",name:"Export latest advisor update to PDF",
      callback:()=>this.exportUpdate().catch(cleanError)});
  }
  async update(){
    const {workspace,vault}=this.app;
    const active=workspace.getActiveViewOfType(MarkdownView);
    const project=projectOf(active?.file) || (await choose(this.app,"Choose a project for the advisor update",
      Object.keys(projects).map(name=>({name}))))?.name;
    if(!project) return;
    const file=vault.getAbstractFileByPath(docName(project));
    if(!file) throw Error("Could not find "+docName(project));
    const leaf=workspace.getLeavesOfType("markdown").find(l=>l.view.file===file) || workspace.getLeaf("tab");
    if(leaf.view.file!==file) await leaf.openFile(file,{active:true});
    workspace.setActiveLeaf(leaf,{focus:true});
    const view=leaf.view;
    if(view.getMode()!=="source") {
      const state=leaf.getViewState();
      await leaf.setViewState({...state,state:{...state.state,mode:"source"}});
    }
    if(leaf.view.file!==file || !leaf.view.editor) throw Error("Open the meeting document in edit mode first.");
    const editor=leaf.view.editor, before=editor.getValue();
    const date=moment().format("YYYY-MM-DD");
    const result=meetings.prepend(before,date);
    if(result.text!==before) {
      // A single undoable insertion preserves any unsaved edits in the open document.
      const pos=result.text.indexOf("## "+date+"\n");
      const added=result.text.slice(pos,pos+result.text.length-before.length);
      if(pos<0 || before.slice(0,pos)+added+before.slice(pos)!==result.text) throw Error("Could not safely locate the first meeting.");
      editor.replaceRange(added,editor.offsetToPos(pos));
    }
    const cursor={line:result.line,ch:0};
    editor.setCursor(cursor);
    editor.scrollIntoView({from:cursor,to:cursor},true);
    editor.focus();
    new Notice("Use Research → Export latest advisor update to PDF for this section only.",6000);
  }
  async exportUpdate(){
    const view=this.app.workspace.getActiveViewOfType(MarkdownView);
    const p=projectOf(view?.file);
    if(!p) throw Error("Open the TTA or Genesis Doc Continuously Updated note first.");
    const file=view.file;
    const text=view.getMode()==="source"?view.editor.getValue():await this.app.vault.read(file);
    const section=meetings.latest(text);
    const message=new Notice("Exporting "+p+" · "+section.date+"…",0);
    try {
      const path=await advisorPDF.render(this.app,file.path,p,section);
      new Notice("Saved to Downloads · "+require("node:path").basename(path),10000);
    } finally {message.hide();}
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
