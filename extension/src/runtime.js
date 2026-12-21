import {spawn} from 'node:child_process';
import {createHash} from 'node:crypto';
import {existsSync, readFileSync} from 'node:fs';
import {join, isAbsolute, resolve} from 'node:path';
import {createInterface} from 'node:readline';
import {fileURLToPath} from 'node:url';

const script = fileURLToPath(new URL('./worker.py',import.meta.url));
const sha = path => createHash('sha256').update(readFileSync(path)).digest('hex');
export function locate(cfg) {
  const path = cfg.runtimeDir?.trim() || process.env.SOFTVOICE_RUNTIME?.trim();
  if (!path || !isAbsolute(path) || !/^[a-z]:[\\/]/i.test(path)) {
    throw Error('请在轻语流设置中填写轻核 0.5.8 的本机运行目录，保存后重新启用。');
  }
  let root=resolve(path);
  if (!existsSync(join(root,'portable-manifest.json'))) root=join(root,'runtime');
  const manifest=join(root,'portable-manifest.json'), python=join(root,'python','python.exe');
  if (!existsSync(manifest)||!existsSync(python)||sha(manifest)!=='2a9de73f82aac5447bd191b5d585cf37e98eec3d4226243df0cfebdadf38dbfb'||
      sha(python)!=='4d6f5f81a4bca11191c4c7c6b43632694d0a4ce74e068619d8fdc161d469859a')
    throw Error('未找到匹配的轻核语音 0.5.8 Windows x64 运行包，请检查目录和版本。');
  if (!Number.isInteger(cfg.device)||cfg.device<0||cfg.device>63) throw Error('显卡编号无效');
  return {root,python};
}

export class Resident {
  constructor(cfg){this.cfg=cfg;this.child=null;this.pending=null;this.ready=null;}
  start(){
    if(this.ready)return this.ready;
    const {root,python}=locate(this.cfg);
    const voiceFile=this.cfg.voiceFile?.trim()||'';
    const input=voiceFile?JSON.stringify({voiceFile,referenceText:this.cfg.referenceText||'',
      download:this.cfg.allowVoiceDownload===true}):'';
    if(input.length>8192)throw Error('音色路径或逐字稿过长。');
    const child=spawn(python,['-I','-B','-X','utf8','-u',script,String(this.cfg.device),...(input?['--voice']:[])],{
      cwd:root, windowsHide:true, shell:false, stdio:['pipe','pipe','ignore'],
    });
    this.child=child;
    const output=createInterface({input:child.stdout,crlfDelay:Infinity});
    const fail=()=>this.close(child,Error('语音引擎已退出，请检查显卡、内存和运行包。'));
    child.once('exit',fail); child.once('error',fail); child.stdin.on('error',fail);
    child.stdout.on('error',fail);
    output.on('line',line=>{
      if(this.child!==child||!this.pending)return;
      let row;
      try{row=JSON.parse(line);}catch{fail();return;}
      const {accept,reject,timer}=this.pending;
      this.pending=null; clearTimeout(timer);
      if(row.ready===false||row.ok===false){
        reject(Error(row.reason||('轻语流合成失败 ('+String(row.error||'engine')+')，请检查运行包、显卡和输出设备。')));
        if(row.ready===false)this.close(child);
      }else accept(row);
    });
    this.ready=this.wait(child,input&&this.cfg.allowVoiceDownload===true?600000:120000);
    if(input)child.stdin.write(input+'\n');
    return this.ready;
  }
  wait(child,ms){
    return new Promise((accept,reject)=>{
      const timer=setTimeout(()=>this.close(child,Error('语音处理超时。')),ms);
      this.pending={accept,reject,timer};
    });
  }
  async synth(text,language='auto',mode='wav'){
    const ready=await this.start();
    if(!ready.ready||!this.child)throw Error('引擎未就绪');
    if(this.pending)throw Error('已有合成任务');
    const reply=this.wait(this.child,180000);
    this.child.stdin.write(JSON.stringify({text,language,mode,volume:this.cfg.volume,cache:this.cfg.cache})+'\n');
    return reply;
  }
  close(child=this.child,error=Error('语音任务已取消')){
    if(!child||this.child!==child)return;
    this.child=null;
    this.ready=null;
    if(this.pending){
      clearTimeout(this.pending.timer);
      this.pending.reject(error);
      this.pending=null;
    }
    if(child.exitCode===null&&!child.killed)child.kill();
  }
}

