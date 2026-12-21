import {ID,LABEL,defaults,group} from './config.js';
import {Resident} from './runtime.js';
import {ToolCallTailer} from './tailer.js';
import {petSayFromEntry} from './parser.js';

const wavTool={
  name:'softvoice_stream_synthesize',
  description:'把用户指定的文字合成为本地 WAV 附件，返回文件句柄。此工具不播放、不发送。桌宠发言直接使用 pet_say。',
  tags:['act'],
  parameters:{type:'object',additionalProperties:false,properties:{
    text:{type:'string',minLength:1,maxLength:300,description:'需要朗读的文字，一次最多 300 个字符。'},
    language:{type:'string',enum:['auto','zh','en','ja'],description:'自动识别，或指定中文、英语、日语。'}
  },required:['text']},
};

export class SoftVoiceStreamWorld {
  constructor(ctx, engine){
    this.id=ID;
    this.cfg=ctx.cfg;
    this.dataDir=ctx.dataDir;
    this.engine=engine??new Resident(this.cfg);
    this.recent=new Set();
    this.queue=[];
    this.host=null;
    this.busy=false;
  }
  envPromptVars(){return {};}
  webUi(){return {config:[group]};}
  tools(){return [{...wavTool,handler:args=>this.wav(args)}];}
  async start(host){
    this.host=host;
    if(this.cfg.readPetSay){
      this.tailer=new ToolCallTailer(this.dataDir,e=>this.receive(e),host.log);
      this.poll();
    }
    this.timer=setInterval(()=>this.poll(),80);
    this.timer.unref?.();
    try {
      const ready=await this.engine.start();
      host.log?.info?.(LABEL+' 就绪 · '+ready.gpu+' · 24 kHz · '+(ready.voice==='custom'?'自定义音色':'内置音色'));
    } catch(error) {
      await this.stop();
      throw error;
    }
  }
  async stop(){
    clearInterval(this.timer);
    this.host=null;
    this.queue.length=0;
    this.recent.clear();
    this.tailer=null;
    this.engine.close();
  }
  paused(){return !this.host||this.host.isPaused?.()===true;}
  poll(){
    if(!this.host)return;
    if(this.paused()){
      this.queue.length=0;
      if(this.busy)this.engine.close();
    }
    if(this.tailer){
      try{this.tailer.poll();}
      catch{if(!this.warned){this.host?.log?.warn?.('轻语流暂时读不到本次运行记录。');this.warned=true;}}
    }
  }
  receive(entry){
    if(this.paused()||!this.cfg.readPetSay)return;
    const item=petSayFromEntry(entry);
    if(!item||this.recent.has(item.key)||!/[\p{L}\p{N}]/u.test(item.text))return;
    this.recent.add(item.key);
    if(this.recent.size>128)this.recent.delete(this.recent.values().next().value);
    if(this.queue.length>=3||item.text.length>300){
      this.host?.log?.warn?.('轻语流略过一条排队过多或超过 300 字符的发言。');return;
    }
    this.queue.push(item.text);
    void this.drain();
  }
  async drain(){
    if(this.busy||this.paused()||!this.queue.length)return;
    this.busy=true;
    try{
      while(this.queue.length&&!this.paused()){
        const text=this.queue.shift();
        try{await this.engine.synth(text,'auto','play');}
        catch(error){this.host?.log?.warn?.(error.message);}
      }
    }finally{this.busy=false;}
  }
  async wav({text,language='auto'}={}){
    if(this.paused())return '[失败] 当前未运行或已暂停。';
    if(typeof text!=='string'||!text.trim()||text.length>300||!['auto','en','zh','ja'].includes(language))return '[失败] 请提供 1 到 300 个字符和有效语言。';
    if(this.busy)return '[失败] 正在合成语音，请稍后再试。';
    this.busy=true;
    const host=this.host;
    try{
      const r=await this.engine.synth(text.trim(),language,'wav');
      if(this.host!==host||this.paused())return '[失败] 语音任务已取消。';
      const bytes=Buffer.from(r.audio,'base64');
      if(bytes.length!==44+r.samples*2||r.samples<1||r.rate!==24000||bytes.toString('ascii',0,4)!=='RIFF'||
          bytes.toString('ascii',8,12)!=='WAVE'||bytes.readUInt32LE(24)!==24000)throw Error('WAV 校验失败。');
      const saved=await host.pushEvent({type:ID+'.audio',origin:'internal',ts:new Date().toISOString(),source:ID,
        senderKey:ID,text:'已生成本地语音附件。',blobs:[{bytes,mime:'audio/wav',name:'speech.wav',fallbackText:'本地合成语音'}]},
        {trigger:'piggyback'});
      const handle=saved.blobs?.[0]?.handle;
      if(!handle)return '[失败] 宿主未提供附件句柄。';
      return JSON.stringify({handle,mime:'audio/wav',sampleRate:r.rate,durationMs:Math.round(r.samples/24),parts:r.parts});
    }catch(error){return '[失败] '+error.message;}
    finally{this.busy=false;void this.drain();}
  }
}

const definition={
  id:ID,label:LABEL,defaults,
  create:ctx=>new SoftVoiceStreamWorld(ctx),
  describe:{tools:[{...wavTool,summary:{zh:'在本机生成 WAV 语音附件。',en:'Synthesize a local WAV attachment.'}}],
    events:[{type:ID+'.audio',description:{zh:'已合成的语音附件。',en:'A synthesized WAV attachment.'}}]},
};
export default definition;

