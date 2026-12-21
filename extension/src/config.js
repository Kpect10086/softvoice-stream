export const ID = 'softvoice-stream';
export const LABEL = '轻语流 · SoftVoice Stream';
export const defaults = () => ({
  enabled: false, runtimeDir: '', device: 0, readPetSay: true, volume: 65, cache: true,
  voiceFile: '', referenceText: '', allowVoiceDownload: false,
});
const prefix = 'worlds.' + ID + '.';
export const group = {
  id: 'world:' + ID, owner: 'world:' + ID,
  schema: {type: 'object', title: LABEL, properties: {
    [prefix+'runtimeDir']: {type:'string', title:'轻核 0.5.8 运行目录', default:'', 'x-hot':false,
      description:'填含 portable-manifest.json 和 python 的本机绝对路径。也可以在启动前设置 SOFTVOICE_RUNTIME。'},
    [prefix+'voiceFile']: {type:'string', title:'自定义音色文件', default:'', 'x-hot':false,
      description:'本机绝对路径，支持轻核 ZIP、3–15 秒中文 WAV 或 .svvoice。留空恢复内置音色。保存后重新挂载扩展。'},
    [prefix+'referenceText']: {type:'string', title:'参考录音的逐字稿', default:'', maxLength:300, 'x-hot':false,
      description:'仅 WAV 需要。填写录音原话，保留语气词。WAV 须为 24 kHz 单声道 PCM16。'},
    [prefix+'allowVoiceDownload']: {type:'boolean', title:'允许为未缓存的音色下载编码器片段', default:false, 'x-hot':false,
      description:'首次导入每个新音色约下载 114 MiB，需临时磁盘空间 1.6 GiB。录音和逐字稿保留在本机。已缓存音色可离线使用。'},
    [prefix+'device']: {type:'integer', title:'Vulkan 显卡编号', default:0, minimum:0, maximum:63, 'x-hot':false},
    [prefix+'readPetSay']: {type:'boolean', title:'自动朗读桌宠 pet_say', default:true, 'x-hot':false,
      description:'仅朗读启用后本次运行中成功的桌宠发言。使用系统默认输出设备，请勿与其他自动朗读扩展同时开启。'},
    [prefix+'volume']: {type:'integer', title:'朗读音量（百分比）', minimum:0, maximum:100, default:65, 'x-hot':true},
    [prefix+'cache']: {type:'boolean', title:'复用相同语句的音频', default:true, 'x-hot':true,
      description:'内存上限 8 MiB。关闭后下次请求清空整句缓存，参考音色特征仍常驻。'},
  }}
};

