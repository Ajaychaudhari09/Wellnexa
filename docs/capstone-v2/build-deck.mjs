import fs from "node:fs/promises";
import path from "node:path";
import { pathToFileURL } from "node:url";

const runtime = process.env.CODEX_PRIMARY_RUNTIME_NODE_MODULES;
const skill = process.env.PRESENTATIONS_SKILL_DIR;
if (!runtime || !skill) throw Error("Set the presentation runtime and helper directories in the environment.");
const { Presentation, PresentationFile } = await import(pathToFileURL(path.join(runtime, "@oai/artifact-tool/dist/artifact_tool.mjs")).href).catch(() => import("@oai/artifact-tool"));
const { makeSpeakerNotesParagraphs } = await import(pathToFileURL(path.join(skill,"container_tools/artifact_tool_utils.mjs")).href);
const out = process.argv[2];
const previews = process.argv[3];
if (!out) throw Error("Supply output filename and optional preview directory");
const deck = Presentation.create({slideSize:{width:1280,height:720}});
const c={bg:"#F6FAFB",ink:"#102631",muted:"#455D68",teal:"#007B75",pine:"#123C3C",line:"#C2D6D7",wash:"#E3F3F1",white:"#FFFFFF",red:"#9A382A",sand:"#FBEFEA"};
const no={style:"solid",fill:"none",width:0};
const line=(fill=c.line,width=2,style="solid")=>({style,fill,width});
const notes=(s, cue, sources)=>{s.speakerNotes.text=makeSpeakerNotesParagraphs({cues:[cue],sources});};
const box=(s,x,y,w,h,fill=c.white,stroke=c.line,geo="rect",name)=>s.shapes.add({name,geometry:geo,position:{left:x,top:y,width:w,height:h},fill,line:stroke?line(stroke):no});
function txt(s,value,x,y,w,h,options={}){
 const {size=21,color=c.ink,bold=false,align="left",valign="middle",name="Text"}=options;
 const p=box(s,x,y,w,h,"none",null,"textbox",name);
 p.text=value; p.text.style={typeface:"Arial",fontSize:size+"pt",color,bold,alignment:align,verticalAlignment:valign,wrap:"none",insets:{left:0,right:0,top:0,bottom:0}};
 return p;
}
function label(s,value,x,y,w,h,{color=c.ink,fill=c.white,stroke=c.line,geo="rect",size=19}={}){
 const p=box(s,x,y,w,h,fill,stroke,geo,value.replaceAll("\n"," "));
 txt(s,value,x+6,y+3,w-12,h-6,{size,color,bold:true,align:"center"});
 return p;
}
function connect(s,a,b,{from="right",to="left",head=true,dashed=false,shade=c.teal,kind="straight"}={}){
 return s.shapes.connect(a,b,{kind,fromSide:from,toSide:to,line:line(shade,2,dashed?"dashed":"solid"),tail:head?{type:"triangle",width:"med",length:"med"}:undefined});
}
function segment(s,x1,y1,x2,y2,opts={}){
 let {dashed=false,shade=c.teal,arrow=false}=opts;
 const p={geometry:"connector",kind:"straight",position:{left:Math.min(x1,x2),top:Math.min(y1,y2),width:Math.abs(x2-x1),height:Math.abs(y2-y1)},line:line(shade,2,dashed?"dashed":"solid")};
 if(arrow)p[x1>x2||y1>y2?"head":"tail"]={type:"triangle",width:"med",length:"med"};
 return s.shapes.add(p);
}
function newSlide(title,section, sub,source){
 const s=deck.slides.add();s.background.fill=c.bg;
 txt(s,section,72,42,1136,25,{size:12,color:c.teal,bold:true,name:"Section"});
 txt(s,title,72,77,1136,62,{size:34,bold:true,name:"Title"});
 if(sub)txt(s,sub.replace(/\.$/,""),72,145,1136,44,{size:18,color:c.muted,name:"Subtitle",valign:"top"});
 segment(s,72,653,1208,653,{shade:c.line});
 txt(s,source||"WellNexa AI / Presentation 2",72,663,1060,30,{size:10,color:c.muted,name:"Source"});
 txt(s,String(deck.slides.items.length).padStart(2,"0"),1155,661,52,32,{size:12,color:c.teal,bold:true,align:"right"});
 return s;
}
function col(s,x,y,title,body,w=505){
 txt(s,title,x,y,w,40,{size:22,bold:true,name:"Panel heading"});
 segment(s,x,y+45,x+w,y+45,{shade:c.line});
 body.forEach((rows,i)=>{const yy=y+61+i*57;txt(s,"0"+(i+1),x,yy,43,30,{size:13,color:c.teal,bold:true});
 txt(s,rows,x+52,yy,w-52,46,{size:19,valign:"top"});});
}
function caption(s,message,y=579){box(s,72,y,1136,53,c.wash,null);txt(s,message,90,y+1,1100,51,{size:17,color:c.pine,bold:true});}
function panel(s,name,sub,x,y,w=336){
 box(s,x,y,w,111,c.white,c.line);txt(s,name,x+19,y+15,w-38,30,{size:20,bold:true,name:"Panel heading"});
 txt(s,sub,x+19,y+52,w-38,46,{size:17,color:c.muted,valign:"top"});
}
function classbox(s,name,body,x,y,w=295,h=145){
 const a=box(s,x,y,w,h,c.white,c.line);
 box(s,x,y,w,44,c.wash,null);
 txt(s,name,x+13,y+3,w-26,38,{size:20,bold:true,name:"Panel heading"});
 txt(s,body,x+13,y+55,w-26,h-62,{size:17,valign:"top"});
 return a;
}
const src=(...x)=>x.map(f=>"Repository: "+f);

{
 const s=deck.slides.add();s.background.fill=c.pine;
 box(s,798,0,482,720,"#0D5654",null);box(s,798,587,482,133,c.teal,null);
 txt(s,"GLS UNIVERSITY",74,76,694,29,{size:14,color:"#98E0D8",bold:true});
 txt(s,"WellNexa AI",72,164,710,100,{size:61,color:c.white,bold:true,name:"Title"});
 txt(s,"A personal health record portal",76,287,675,53,{size:29,color:c.white,name:"Subtitle"});
 txt(s,"MCA Capstone Project, Presentation 2",76,371,680,45,{size:20,color:"#BDDFDF"});
 txt(s,"11 December 2026",76,600,640,38,{size:18,color:c.white});
 txt(s,"REVIEW DRAFT",818,632,400,29,{size:14,color:c.white,bold:true});
 notes(s,"Introduce a patient’s path from a medical report to a confirmed result that a verified doctor can see with consent.",["Original WellNexa AI project proposal and Presentation 2 deck"]);
}
{
 const s=newSlide("A patient controls the path from report to follow-up","01  PROJECT SCOPE","WellNexa organizes records and shares selected information with permission.");
 const cards=[["Patient","Uploads a report, checks values,\nand chooses what to share."],["Verified doctor","Reviews appointments and\nconsented categories."],["Local administrator","Shows governance on a local\ndemo with synthetic records."]];
 cards.forEach(([a,b],i)=>panel(s,a,b,72+i*382,249,359));
 caption(s,"Public access is for patients and approved doctors. Hosted staff tooling requires verification.");
 notes(s,"The local admin account is separate from the public system. Report review is informational and does not diagnose a condition.",src("backend/care.py", "backend/files.py", "backend/main.py"));
}
{
 const s=newSlide("Ten modules cover records, care and everyday health","01  PROJECT SCOPE","The agreed scope groups shared boundaries such as account security and consent across modules.");
 col(s,72,209,"Health records and care",["Health profile","Reports and OCR review","Prescriptions and medicines","Doctor portal and appointments","Health dashboard and timeline"]);
 col(s,659,209,"Daily wellness and assistance",["Nutrition","Fitness and lifestyle","Mental wellness","Nexa health education","Reminders"]);
 notes(s,"The dashboard reads the same underlying records. Optional device sync, background delivery, pharmacy transactions and external EHR integration are outside what this draft demonstrates.",src("frontend/src/patient.tsx","frontend/src/care.tsx","backend/health.py","backend/education.py"));
}
{
 const s=newSlide("The API separates browser access from private data","02  ARCHITECTURE","Candidate topology. The hosted database migration and storage checks are release gates.");
 const n=label(s,"Web browser\nNext.js and React",72,243,240,95,{fill:c.white});
 const a=label(s,"Application API\nFastAPI",408,243,220,95,{fill:c.wash});
 const d=label(s,"PostgreSQL\nSupabase when hosted",770,229,414,72);
 const o=label(s,"Private document storage",770,343,414,72);
 const w=label(s,"Tesseract OCR worker",770,457,414,72);
 connect(s,n,a);connect(s,a,d,{kind:"elbow"});connect(s,a,o,{kind:"elbow"});connect(s,a,w,{kind:"elbow"});
 txt(s,"HTTPS",327,220,72,28,{size:13,color:c.teal,align:"center"});
 txt(s,"Local demo and normal mode use separate data.",74,394,602,43,{size:17,color:c.muted});
 txt(s,"The public deployment must run in normal mode.",74,449,602,43,{size:17,color:c.muted});
 notes(s,"The browser uses the API for business actions. Original files follow the configured storage path. SQLAlchemy metadata and Alembic belong to the candidate data layer; check runtime integration before presenting it as live.",src("frontend/","backend/main.py","backend/store.py","backend/storage.py","migrations/"));
}
{
 const s=newSlide("Use cases for the patient and the doctor","02  DESIGN","Associations show which person initiates each use case.");
 box(s,283,220,713,346,"none",c.line);
 txt(s,"WellNexa",308,232,200,37,{size:18,bold:true});
 const p=label(s,"«actor»\nPatient",72,339,152,76,{fill:c.bg,stroke:null,size:18});
 const d=label(s,"«actor»\nVerified doctor",1048,339,160,76,{fill:c.bg,stroke:null,size:18});
 const p1=label(s,"Upload and review\na medical report",313,280,260,72,{geo:"ellipse",fill:c.wash,size:16});
 const p2=label(s,"Manage sharing",313,384,260,72,{geo:"ellipse",fill:c.wash,size:16});
 const a=label(s,"Manage\nappointments",508,476,266,70,{geo:"ellipse",fill:c.white,size:16});
 const d1=label(s,"View consented\nrecords",713,280,250,72,{geo:"ellipse",fill:c.wash,size:16});
 const d2=label(s,"Add a clinical note",713,384,250,72,{geo:"ellipse",fill:c.wash,size:16});
 for(const u of [p1,p2,a])connect(s,p,u,{head:false,shade:c.muted,kind:"elbow"});
 for(const u of [d1,d2,a])connect(s,d,u,{from:"left",to:"right",head:false,shade:c.muted,kind:"elbow"});
 notes(s,"The actor is a person with a role. Verification and an active category grant precede clinician access.",src("backend/care.py","backend/files.py"));
}
{
 const s=newSlide("Domain classes for documents and consent","02  DESIGN","A logical class view. The ERD separately describes PostgreSQL tables.");
 const u=classbox(s,"Account","id: String\nrole: Role",75,294,283,141);
 const f=classbox(s,"MedicalDocument","status: String\nconfirm(items): Result",475,209,300,155);
 const g=classbox(s,"ConsentGrant","category: String\nexpires: Integer",475,420,300,141);
 const e=classbox(s,"ReviewedRecord","kind: String\ncreated: Integer",914,209,293,155);
 connect(s,u,f,{head:false,kind:"elbow",shade:c.muted});
 connect(s,u,g,{head:false,kind:"elbow",shade:c.muted});
 connect(s,f,e,{head:false,shade:c.muted});
 txt(s,"1",371,268,25,29,{size:15});
 txt(s,"0..*",420,227,51,29,{size:15});
 txt(s,"1",375,441,24,26,{size:15});
 txt(s,"0..*",420,490,50,26,{size:15});
 txt(s,"0..1",785,245,53,29,{size:15});
 txt(s,"0..*",867,245,44,29,{size:15});
 caption(s,"Links to an OCR document are optional: a patient can also make manual entries.");
 notes(s,"The Account–ConsentGrant association shown is the patient side. The ERD shows independent patient and doctor foreign keys. Some class names are explanatory domain labels, not declarations of Python classes or SQL tables.",src("backend/care.py","backend/files.py","backend/schema_models.py","backend/store.py"));
}
{
 const s=newSlide("Booking request and transaction","02  DESIGN","The API checks the patient, clinician and requested time before inserting a booking.");
 const centers=[175,532,1000];
 box(s,98,307,1062,248,"none",c.line);
 txt(s,"alt",111,309,65,27,{size:13,color:c.teal,bold:true});
 segment(s,98,378,1160,378,{dashed:true,shade:c.line});
 ["Patient","FastAPI","PostgreSQL"].forEach((v,i)=>{label(s,v,centers[i]-105,207,210,48,{fill:c.wash,size:17});segment(s,centers[i],255,centers[i],555,{dashed:true,shade:c.line});});
 function msg(a,b,y,text,opt={}){const x1=centers[a],x2=centers[b];txt(s,text,Math.min(x1,x2)+4,y-29,Math.abs(x2-x1)-8,26,{size:15,align:"center"});segment(s,x1,y,x2,y,{arrow:true,...opt});}
 msg(0,1,293,"POST /api/appointments");
 txt(s,"[validation fails]",614,310,300,27,{size:13,color:c.red});
 msg(1,0,354,"422 with a validation message",{dashed:true,shade:c.red});
 txt(s,"[validation passes]",112,382,351,30,{size:13,color:c.teal});
 msg(1,2,428,"Insert appointment and audit event");
 msg(2,1,480,"Commit accepted request",{dashed:true});
 msg(1,0,531,"201 with appointment ID",{dashed:true});
 caption(s,"Current slot uniqueness guards matching start times. Interval conflicts need separate validation.");
 notes(s,"The 422 response is the alternate path and does not occur after a successful insert. Show a future doctor slot, not a claim that arbitrary overlapping periods are prevented.",src("backend/care.py: book","backend/store.py: transaction and slot indexes"));
}
{
 const s=newSlide("A report becomes a record after review","02  DESIGN","Activity view of ingestion, extraction and confirmation.");
 const start=box(s,72,297,20,20,c.ink,null,"ellipse");
 const u=label(s,"Upload",109,272,109,68,{size:17});
 const v=label(s,"Valid?",244,259,116,94,{geo:"diamond",fill:c.wash,size:15});
 const o=label(s,"Extract",387,272,118,68,{size:17});
 const z=label(s,"Ready?",533,259,116,94,{geo:"diamond",fill:c.wash,size:15});
 const r=label(s,"Review or\ncorrect",674,272,154,68,{fill:c.wash,size:17});
 const c1=label(s,"Confirm and\nsave",866,272,159,68,{fill:c.wash,size:17});
 const e=box(s,1070,294,26,26,c.white,c.teal,"ellipse");box(s,1076,300,14,14,c.teal,null,"ellipse");
 const b=[start,u,v,o,z,r,c1,e];for(let i=0;i<b.length-1;i++)connect(s,b[i],b[i+1]);
 const f=label(s,"Reject the file",218,429,169,61,{fill:c.sand,size:15});
 const q=label(s,"Show retry option",501,429,180,61,{fill:c.sand,size:15});
 connect(s,v,f,{from:"bottom",to:"top",shade:c.red});
 connect(s,z,q,{from:"bottom",to:"top",shade:c.red});
 const fEnd=box(s,292,519,22,22,c.white,c.red,"ellipse");box(s,298,525,10,10,c.red,null,"ellipse");
 const qEnd=box(s,580,519,22,22,c.white,c.red,"ellipse");box(s,586,525,10,10,c.red,null,"ellipse");
 connect(s,f,fEnd,{from:"bottom",to:"top",shade:c.red});
 connect(s,q,qEnd,{from:"bottom",to:"top",shade:c.red});
 txt(s,"[yes]",361,274,33,24,{size:10,color:c.teal});
 txt(s,"[yes]",648,274,33,24,{size:10,color:c.teal});
 txt(s,"[no]",310,375,70,24,{size:13,color:c.red});
 txt(s,"[no]",602,375,70,24,{size:13,color:c.red});
 caption(s,"Confirmed values populate WellNexa’s own timeline. No external EHR is involved.");
 notes(s,"The dedicated UML source expands this projection into activity partitions and decision guards. The worker creates candidates and does not independently confirm them.",src("backend/files.py","backend/ocr_worker.py","backend/health.py"));
}
{
 const s=newSlide("PostgreSQL relationships for the report workflow","03  DATA DESIGN","Representative physical tables from the candidate metadata. Hosted schema remains unverified.");
 const u=classbox(s,"users","PK  id\nUQ  email",76,285,270,153);
 const e=classbox(s,"entries","PK  id\nFK  owner → users.id",461,216,310,150);
 const d=classbox(s,"documents","PK/FK  id → entries.id\nNullable  storage_path",891,216,316,150);
 const g=classbox(s,"grants","PK  id\nFK  patient, doctor → users.id",461,437,353,137);
 connect(s,u,e,{head:false,kind:"elbow",shade:c.muted});connect(s,e,d,{head:false,shade:c.muted});connect(s,u,g,{head:false,kind:"elbow",shade:c.muted});
 txt(s,"1 : 0..*",365,278,100,27,{size:15,color:c.teal});
 txt(s,"1 : 0..1",787,254,97,27,{size:15,color:c.teal});
 txt(s,"1 : 0..* per role",347,506,116,27,{size:12,color:c.teal});
 txt(s,"PK primary key   FK foreign key   UQ unique",77,607,1057,29,{size:13,color:c.muted});
 notes(s,"Each document row requires one entries row. An entries row can have no document row. The two grants foreign keys model patient and doctor separately. Encrypted lab values may live in entries, not in a separate labs table.",src("backend/schema_models.py","migrations/versions/0001_wellnexa_baseline.py"));
}
{
 const s=newSlide("Data dictionary for the core record flow","03  DATA DESIGN","Key examples. The companion dictionary lists the remaining fields.");
 const heads=["Field","PostgreSQL type","Key or rule","Meaning"];
 const ax=[72,389,583,812], widths=[317,194,229,396];
 for(let i=0;i<4;i++){box(s,ax[i],211,widths[i],50,c.pine,null);txt(s,heads[i],ax[i]+12,212,widths[i]-24,48,{size:16,color:c.white,bold:true});}
 const rows=[["users.id","TEXT","Primary key","Account identifier"],["entries.owner","TEXT","FK, required","Owner of the health entry"],["entries.payload","BYTEA","Required","Encrypted record details"],["documents.id","TEXT","PK and FK","Links file metadata to entry"],["documents.storage_path","TEXT","Nullable","Reference to a stored object"],["grants.expires","BIGINT","Required","Expiry, Unix seconds"]];
 for(let j=0;j<rows.length;j++)for(let i=0;i<4;i++){
  const y=261+j*55;box(s,ax[i],y,widths[i],55,j%2?c.bg:c.white,c.line);
  txt(s,rows[j][i],ax[i]+12,y+1,widths[i]-24,52,{size:16});}
 notes(s,"Examples are drawn from the SQLAlchemy candidate metadata; validate types, defaults and permissions against the schema you actually deploy.",src("backend/schema_models.py","docs/capstone-v2/data-dictionary.md"));
}
{
 const s=newSlide("What Nexa does with a health question","04  AI AND SAFETY","Educational guidance from reviewed sources. Nexa does not diagnose or prescribe.");
 col(s,72,222,"Current code",["Recognizes intent and health terms","Ranks approved source summaries","Returns extractive text with sources","Reads eligible records only after opt-in"]);
 col(s,654,222,"Evaluate before claiming more",["Test relevance and citation support","Measure English and Hinglish cases","Refuse unsupported and unsafe advice","Label generation or vector search as proposed"]);
 caption(s,"OCR extracts candidate values. Human review establishes what enters the timeline.");
 notes(s,"An optional local ranking path can reorder eligible public source summaries. It does not make the default path generative RAG. The example question “What does HbA1c mean?” should link to the reviewed source if available.",src("backend/education.py","backend/ml.py","backend/local_model.py","backend/ocr_worker.py"));
}
{
 const s=newSlide("Screens to show during the live walkthrough","05  GUI AND DEMO","The panels describe app screens. Use screenshots only after recording a verified run.");
 [[ "Account", "Sign in and show the email\nverification state."],[ "Reports", "Open a synthetic report and\ncheck extracted values."],[ "Timeline", "Show the confirmed entry\nand its report source."],[ "Sharing", "Grant one record category\nand revoke it."],[ "Doctor portal", "Show what a verified doctor\ncan see during the grant."],[ "Local admin", "Show review and counts\nusing local synthetic data." ]].forEach(([a,b],i)=>panel(s,a,b,72+(i%3)*382,227+Math.floor(i/3)*135,357));
 caption(s,"Use synthetic data with either mode. Never use shared demo credentials on the public site.");
 notes(s,"Have a rehearsed local fallback. If the hosted doctor flow is not ready, show only the verified hosted patient flow and label the local portions of the demonstration.",src("frontend/src/account.tsx","frontend/src/patient.tsx","frontend/src/care.tsx"));
}
{
 const s=newSlide("What makes the project useful to a patient","05  GUI AND DEMO","The demo makes one complete workflow visible instead of claiming broad market superiority.");
 col(s,72,231,"Patient outcome",["Check extracted values before saving","Find the original report from the record","Choose the categories a doctor can see","Revoke the grant after the visit"]);
 col(s,654,231,"Evidence to show before release",["Synthetic patient and doctor walkthrough","Verified email and protected storage","Schema migration and restore rehearsal","Actual screenshots from the tested build"]);
 caption(s,"Present what the build demonstrates and name the checks that still need to run.");
 notes(s,"Start with the public tutorial, then follow the synthetic report to the timeline and the patient's decision to share. Reserve the detailed dictionary for questions.",src("backend/files.py","backend/care.py","RENDER_SETUP.md"));
}
const pptx = await PresentationFile.exportPptx(deck);
await pptx.save(out);
if(previews){
 await fs.mkdir(previews,{recursive:true});
 for(const [i,s] of deck.slides.items.entries()){
  const b=await deck.export({slide:s,format:"png",scale:1});
  await fs.writeFile(path.join(previews,`slide-${String(i+1).padStart(2,"0")}.png`),new Uint8Array(await b.arrayBuffer()));
 }
}
