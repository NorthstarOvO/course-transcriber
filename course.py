import os, re, wave, queue, time, threading, ctypes, sys
import subprocess, msvcrt
from pathlib import Path
from datetime import datetime
import tkinter as tk
from tkinter import ttk, filedialog, messagebox
from tkinter.scrolledtext import ScrolledText
import numpy as np
import av, soundcard as sc
from uuid import uuid4
from contextlib import ExitStack

HOME = Path.home()
ROOT = HOME/'Desktop'/'课程转写稿'
MODELS = Path(os.environ.get('COURSE_MODEL_CACHE', HOME/'.cache'/'course-transcriber'))
RATE = 16000
HELPER=Path(__file__).with_name('app_audio.exe')
SYSTEM='全部系统声音（默认输出设备）'

def audio_apps():
    if not HELPER.is_file(): return {}
    listing=subprocess.run([str(HELPER)],capture_output=True,encoding='utf8',
        creationflags=subprocess.CREATE_NO_WINDOW,check=True,timeout=5)
    choices=[]
    for row in listing.stdout.splitlines():
        pid,born,state,name=row.split('\t',3)
        if int(pid)==os.getpid():continue
        mumu=name.lower()=='mumunxmain.exe'
        label='MuMu 模拟器（含子进程）' if mumu else name
        tag={'0':'窗口','1':'音频会话','2':'音频活动'}[state]
        choices.append((not mumu,-int(state),label+'  ·  '+tag+'  ·  PID '+pid,(pid,born,label)))
    return {label:key for _,_,label,key in sorted(choices)}

def app_capture(target,stop,emit,pause):
    pid,born,name=target
    while not stop.is_set():
        if pause.is_set():
            stop.wait(.05)
            continue
        with subprocess.Popen([str(HELPER),pid,born],stdout=subprocess.PIPE,stderr=subprocess.PIPE,
                              bufsize=0,creationflags=subprocess.CREATE_NO_WINDOW) as proc:
            handle=ctypes.c_void_p(msvcrt.get_osfhandle(proc.stdout.fileno()))
            available=ctypes.c_ulong()
            ready=False
            last=time.monotonic()
            frames=0
            try:
                while not stop.is_set() and not pause.is_set():
                    ok=ctypes.windll.kernel32.PeekNamedPipe(handle,None,0,None,ctypes.byref(available),None)
                    if not ok or proc.poll() is not None:
                        code=proc.wait(timeout=1)
                        if code==3: raise RuntimeError('所选应用已退出或重启。请刷新并重新选择，未切换到系统声音。')
                        raise RuntimeError('应用采集失败，未切换到系统声音。'+proc.stderr.read().decode(errors='replace'))
                    size=6400 if ready else 4
                    if available.value<size:
                        if not ready and time.monotonic()-last>9:
                            raise RuntimeError('所选应用的音频接口无响应。请刷新后重选。')
                        # Windows may suspend the stream when no app is rendering.
                        # Keep course time without sampling any other device.
                        if ready and time.monotonic()-last-frames/RATE>.46:
                            n=available.value//2*2
                            block=np.zeros(3200,dtype='<i2')
                            if n:block[:n//2]=np.frombuffer(proc.stdout.read(n),'<i2')
                            frames+=len(block)
                            emit('level',float(np.abs(block.astype(float)).max()/32768))
                            yield block
                        stop.wait(.015)
                        continue
                    data=proc.stdout.read(size)
                    if not ready:
                        if data!=b'LIVE':raise RuntimeError('应用录音接口未就绪')
                        ready=True
                        last=time.monotonic()
                        emit('device',name)
                    else:
                        block=np.frombuffer(data,'<i2')
                        frames+=len(block)
                        emit('level',float(np.abs(block.astype(float)).max()/32768))
                        yield block
                if ready:
                    if ctypes.windll.kernel32.PeekNamedPipe(handle,None,0,None,ctypes.byref(available),None):
                        n=available.value//2*2
                        if n:
                            frames+=n//2
                            yield np.frombuffer(proc.stdout.read(n),'<i2')
                    gap=int((time.monotonic()-last)*RATE)-frames
                    if gap>0: yield np.zeros(min(gap,RATE),dtype='<i2')
            finally:
                if proc.poll() is None:proc.terminate()
model = None
LANGS={'自动识别':None,'英语课·中英':'mixed','纯英文':'en','中文为主':'zh'}
PRESETS={
    '英语课':'时态、语态、主语、谓语、定语从句、虚拟语气、例句、阅读理解',
    '高等数学':'高等数学，非零实数的倒数。例题，求函数的导数。',
    '离散·关系':'离散数学、二元关系、自反性、对称性、传递性、等价关系',
    '离散·图论':'离散数学、图论、顶点、度数列、邻接矩阵、可达矩阵、连通分量、欧拉图、哈密顿图',
    'C 语言':'C语言、指针、数组、指针变量、地址、下标越界',
    'Python':'Python、列表、元组、字典、迭代器、NumPy、pandas、DataFrame',
    '机器学习':'机器学习、梯度下降、学习率、损失函数、收敛',
}

def vocabulary(choice,title,extra,lang):
    if choice=='自动匹配':
        choice='通用'
        for pattern,name in [('英语|英文|四六级|四级听力|六级听力|english|cet[- ]?[46]|雅思|托福','英语课'),
                             ('高数|高等数学|微积分','高等数学'),('图论|欧拉图','离散·图论'),
                             ('离散|等价关系','离散·关系'),('C *语言|指针|数组','C 语言'),
                             ('机器学习|深度学习|梯度下降','机器学习'),('python|numpy|pandas','Python')]:
            if re.search(pattern,title,re.I) and lang!='en':
                choice=name
                break
    if choice=='通用' and lang=='mixed': choice='英语课'
    words=[]
    context=PRESETS['高等数学'] if choice=='高等数学' else ''
    for item in re.split(r'[,，、;；。\n]+',extra+'、'+('' if context else PRESETS.get(choice,''))):
        word=item.strip()
        if word and word.casefold() not in {w.casefold() for w in words}:
            words.append(word)
    sep=', ' if lang=='en' else '、'
    limited=len(words)>24 or len(sep.join(words))>130
    words=words[:24]
    while len(words)>1 and len(sep.join(words))>130: words.pop()
    return choice,(sep.join(words)[:130]+('.' if lang=='en' else '。') if words else '')+context,limited

def stamp(t):
    s,ms=divmod(round(t*1000),1000)
    return f'{s//3600:02}:{s//60%60:02}:{s%60:02},{ms:03}'

def clean(s):
    return re.sub(r'[<>:"/\\|?*\x00-\x1f]', '_', s).strip(' .')[:64] or '未命名'

def decode(path):
    with av.open(str(path)) as src:
        if not src.streams.audio:
            raise ValueError('文件中没有音轨')
        conv=av.AudioResampler(format='s16', layout='mono',rate=RATE)
        for frame in src.decode(audio=0):
            frame.pts=None
            for out in conv.resample(frame):
                yield out.to_ndarray().flatten()
        for out in conv.resample(None):
            yield out.to_ndarray().flatten()

def chunks(stream,seconds):
    buf=np.empty(0,np.int16)
    n=seconds*RATE
    for block in stream:
        buf=np.concatenate((buf,block))
        while len(buf)>=n:
            # Cut at a quiet spot in the final two seconds.
            energies=np.abs(buf[n-2*RATE:n].astype(float).reshape(50,-1)).mean(axis=1)
            cut=n-2*RATE+int(energies.argmin())*640+320
            yield buf[:cut]
            buf=buf[cut:]
    if len(buf): yield buf

def capture(stop,emit,pause):

    speaker=sc.default_speaker()
    mic=sc.get_microphone(speaker.id, include_loopback=True)
    if not mic.isloopback: raise RuntimeError('未找到系统声音回环设备')
    while not stop.is_set():
        if pause.is_set():
            stop.wait(.05)
            continue
        with mic.recorder(samplerate=48000,channels=2) as rec:
            emit('device',speaker.name)
            while not stop.is_set() and not pause.is_set():
                a=rec.record(numframes=9600).mean(axis=1).reshape(-1,3).mean(axis=1)
                if pause.is_set(): break
                emit('level',float(np.max(np.abs(a))))
                yield (np.clip(a,-1,1)*32767).astype('<i2')

def savewav(path,a):
    with wave.open(str(path),'wb') as w:
        w.setparams((1,2,RATE,0,'NONE',''))
        w.writeframes(a.tobytes())

def language_spans(audio,mode):
    from faster_whisper.vad import get_speech_timestamps, VadOptions
    spans=get_speech_timestamps(audio,VadOptions(min_silence_duration_ms=410 if mode=='mixed' else 480,
        min_speech_duration_ms=100,speech_pad_ms=200))
    for span in spans:
        start,end=span['start'],span['end']
        yield start,end,audio[start:end]

def recognize(a,lang,terms=''):
    global model
    if model is None:
        from faster_whisper import WhisperModel
        class ClassroomModel(WhisperModel):
            # Detection and transcription both request the same padded spectrogram.
            # Keep just the current span and only reuse an exact match.
            cached=None
            def encode(self,features):
                if self.cached is not None and np.array_equal(features,self.cached[0]):
                    return self.cached[1]
                output=super().encode(features)
                self.cached=(features.copy(),output)
                return output
        MODELS.mkdir(parents=True,exist_ok=True)
        model=ClassroomModel('small',download_root=str(MODELS),device='cpu',compute_type='int8',cpu_threads=6,local_files_only=os.environ.get('COURSE_OFFLINE')=='1')
    audio=a.astype(np.float32)/32768
    if lang in (None,'mixed'):
        lines=[]
        english=', '.join(w.strip() for w in re.split('[、，。,]',terms) if re.search('[a-zA-Z]',w) and w.isascii())
        for start,end,part in language_spans(audio,lang):
            # Mirror generate_segments: exclude the trailing feature frame before padding.
            features=model.feature_extractor(part)
            detected,confidence,probs=model.detect_language(features=features[:,:-1])
            if detected not in ('zh','en') and (lang=='mixed' or confidence<.6):
                scores=dict(probs)
                detected=max(('zh','en'),key=lambda k:scores.get(k,0))
            hint=english if detected=='en' else ('以下是简体中文课堂讲解。'+terms if detected=='zh' else '')
            segs,_=model.transcribe(part,language=detected,task='transcribe',beam_size=1,
                initial_prompt=hint or None,condition_on_previous_text=False,temperature=0)
            for s in segs:
                left=start/RATE+s.start
                right=min(end/RATE,start/RATE+s.end)
                if s.text.strip() and right>left: lines.append((left,right,s.text.strip()))
        return lines
    segs,_=model.transcribe(audio,language=lang,beam_size=3,
        initial_prompt=(('以下是简体中文课堂讲解。' if lang=='zh' else '')+terms) or None,
        vad_filter=True,vad_parameters=dict(min_silence_duration_ms=450),
        condition_on_previous_text=False,temperature=0)
    return [(s.start,s.end,s.text.strip()) for s in segs if s.text.strip()]

class Session:
    def __init__(self,parent,title):
        self.target=None
        self.parent=parent.resolve()
        self.name=datetime.now().strftime('%Y-%m-%d_%H%M%S_')+clean(title)
        self.folder=self.parent/('.转写中_'+uuid4().hex)
        self.pause=threading.Event()
        self.discard=threading.Event()
        self.owned={}

    def create(self,path,mode,**options):
        f=path.open(mode,**options)
        self.owned[path]=os.fstat(f.fileno())
        return f

    def finish(self):
        if not self.folder.exists(): return None
        if self.folder.resolve()!=self.folder or self.folder.parent!=self.parent:
            raise RuntimeError('工作目录已变化，请检查文件夹')
        if self.discard.is_set():
            for path,identity in self.owned.items():
                if not path.exists(): continue
                if path.resolve()!=path or not os.path.samestat(identity,path.stat()):
                    raise RuntimeError('文件已被替换，已停止清理')
                path.unlink()
            audio=self.folder/'音频'
            if audio.exists(): audio.rmdir()
            self.folder.rmdir()
            return None
        target=self.parent/self.name
        if target.exists(): target=self.parent/(self.name+'_'+uuid4().hex[:8])
        return self.folder.rename(target)

def run(folder,title,source,lang,stop,emit,terms='',session=None):
    live=source is None
    if session is None:
        session=Session(folder.parent,title)
        session.folder=folder
    folder.mkdir(parents=True)
    audio=folder/'音频'
    audio.mkdir()
    jobs=queue.Queue()
    errors=[]
    def produce():
        ctypes.windll.ole32.CoInitializeEx(None,0)
        ctypes.windll.kernel32.SetThreadExecutionState(0x80000001)
        try:
            def file_stream():
                for block in decode(source):
                    while session.pause.is_set() and not stop.wait(.05): pass
                    if stop.is_set(): break
                    yield block
            if not live:stream=file_stream()
            elif session.target:stream=app_capture(session.target,stop,emit,session.pause)
            else:stream=capture(stop,emit,session.pause)
            offset=0
            for i,a in enumerate(chunks(stream,10 if live else 28)):
                if session.discard.is_set(): break
                path=audio/f'{i+1:05}_{stamp(offset/RATE).replace(":","-")}.wav'
                with session.create(path,'xb') as handle:
                    with wave.open(handle,'wb') as w:
                        w.setparams((1,2,RATE,0,'NONE',''))
                        w.writeframes(a.tobytes())
                jobs.put((offset,path))
                offset+=len(a)
                emit('progress',(offset/RATE,jobs.qsize()))
                if not live:
                    while jobs.qsize()>2 and not stop.wait(.1): pass
                    if stop.is_set(): break
        except Exception as e:
            errors.append(e)
        finally:
            jobs.put(None)
            ctypes.windll.kernel32.SetThreadExecutionState(0x80000000)
            ctypes.windll.ole32.CoUninitialize()
    count=0
    previous=0
    with ExitStack() as stack:
        txt,md,sub=[stack.enter_context(session.create(folder/name,'x',encoding='utf8'))
                    for name in ('文稿.txt','文稿.md','字幕.srt')]
        origin=source or (session.target[2] if session.target else '系统声音')
        md.write(f'# {title}\n\n{datetime.now():%Y-%m-%d %H:%M} · {origin} · 自动转写，数字和术语请核对。\n\n')
        md.flush()
        t=threading.Thread(target=produce)
        t.start()
        try:
            while (job:=jobs.get()) is not None:
                while not live and session.pause.is_set() and not stop.wait(.05): pass
                if session.discard.is_set(): break
                offset,path=job
                with wave.open(str(path),'rb') as w:
                    a=np.frombuffer(w.readframes(w.getnframes()),'<i2')
                hints=terms() if callable(terms) else terms
                for start,end,line in recognize(a,lang,hints):
                    if session.discard.is_set(): break
                    limit=(offset+len(a))/RATE
                    left=max(previous,min(offset/RATE+start,limit-0.001))
                    right=min(limit,max(left+0.001,offset/RATE+end))
                    if right<=left: continue
                    begin=stamp(left)
                    finish=stamp(right)
                    previous=right
                    count+=1
                    text=f'[{begin[:8]}] {line}'
                    txt.write(text+'\n')
                    md.write(text+'\n\n')
                    sub.write(f'{count}\n{begin} --> {finish}\n{line}\n\n')
                    emit('text',text)
                for file in (txt,md,sub): file.flush()
                emit('donepart',((offset+len(a))/RATE,jobs.qsize()))
        finally:
            if sys.exc_info()[0]: stop.set()
            if model is not None: model.cached=None
            t.join()
    if errors: raise errors[0]
    return count

class App:
    def __init__(self,r):
        self.r=r
        self.caption='课程转写  ·  1.5  ·  本地离线'
        r.title(self.caption)
        r.configure(bg='#f3f6fa')
        r.minsize(690,570)
        r.option_add('*Font','{Microsoft YaHei UI} 10')
        f=tk.Frame(r,bg='#f3f6fa',padx=22,pady=16)
        f.pack(fill='both',expand=True)
        def row():
            b=tk.Frame(f,bg='#f3f6fa')
            b.pack(fill='x',pady=4)
            return b
        def label(b,s,**kw):
            l=tk.Label(b,text=s,bg='#f3f6fa',fg='#18324a',anchor='w',**kw)
            l.pack(side='left')
            return l
        def button(b,s,cmd,color='#31546c'):
            x=tk.Button(b,text=s,command=cmd,bg=color,fg='white',relief='flat',padx=12,pady=6,cursor='hand2')
            x.pack(side='left',padx=(0,8))
            return x
        b=row()
        label(b,'课程转写',font=('Microsoft YaHei UI',17,'bold'))
        label(b,'     最小化后继续转写  ·  不采集麦克风')
        b=row()
        self.group=ttk.Combobox(b,values=['学校课程','聚创考研','其他课程'],width=10,state='readonly')
        self.group.current(0)
        self.group.pack(side='left')
        label(b,'   课名 ')
        self.title=ttk.Entry(b)
        self.title.pack(side='left',fill='x',expand=True)
        self.lang=ttk.Combobox(b,values=list(LANGS),width=13,state='readonly')
        self.lang.current(0)
        self.lang.pack(side='left',padx=(8,0))
        b=row()
        self.mode=tk.StringVar(value='自动匹配')
        self.extra=tk.StringVar()
        self.preset=ttk.Combobox(b,values=['自动匹配','通用',*PRESETS],textvariable=self.mode,width=10,state='readonly')
        self.preset.pack(side='left')
        label(b,'   补词 ')
        self.terms=ttk.Entry(b,textvariable=self.extra)
        self.terms.pack(side='left',fill='x',expand=True)
        self.hint=label(row(),'')
        self.hint.config(font=('Microsoft YaHei UI',9),fg='#007971')
        self.source_title=''
        for variable in (self.mode,self.extra): variable.trace_add('write',self.refresh)
        self.title.bind('<KeyRelease>',self.refresh)
        self.lang.bind('<<ComboboxSelected>>',self.refresh)
        self.refresh()
        b=row()
        label(b,'直播音源  ')
        self.apps={}
        self.pick=ttk.Combobox(b,values=[SYSTEM],state='readonly')
        self.pick.current(0)
        self.pick.pack(side='left',fill='x',expand=True,padx=(0,8))
        self.reload=button(b,'刷新应用',self.refresh_apps)
        self.pick.bind('<<ComboboxSelected>>',self.source_changed)
        b=row()
        self.base=ROOT
        self.choose=button(b,'保存位置…',self.choose_folder)
        self.location=ttk.Entry(b,state='readonly')
        self.location.pack(side='left',fill='x',expand=True)
        self.destination=tk.StringVar(value=str(ROOT))
        self.location.config(textvariable=self.destination)
        b=row()
        self.live=button(b,'▶  开始直播 / 回放',lambda:self.start(None),'#007971')
        self.file=button(b,'导入音视频',self.select)
        self.pause=button(b,'暂停',self.toggle_pause)
        self.end=button(b,'停止并保存',self.stop,'#007971')
        self.drop=button(b,'停止不保存',self.cancel,'#ad4c3c')
        for x in (self.pause,self.end,self.drop): x.config(state='disabled')
        b=row()
        button(b,'打开文稿目录',self.open)
        self.review=button(b,'复制校对任务',self.copy_review)
        self.review.config(state='disabled')
        label(b,'  保存后可复制给 Codex，核对并补入原笔记')
        self.status=label(row(),'就绪  ·  先选好耳机或扬声器，再开始。课名可留空。')
        b=row()
        self.level=ttk.Progressbar(b,length=125)
        self.level.pack(side='left')
        self.device=label(b,'  直播会收录默认输出设备上的所有声音')
        self.device.config(width=46)
        self.box=ScrolledText(f,width=72,height=8,wrap='word',relief='flat',padx=10,pady=8,fg='#18324a',spacing3=5,state='disabled')
        self.box.pack(fill='both',expand=True,pady=6)
        label(row(),'录制中暂存到所选位置  ·  暂停时长不计入字幕时间  ·  请在获准时使用')
        self.active=False
        self.asking=False
        self.folder=ROOT
        self.q=queue.Queue()
        self.refresh_apps()
        r.protocol('WM_DELETE_WINDOW',self.close)
        self.tick()

    def refresh(self,*args):
        name,self.hints,limited=vocabulary(self.mode.get(),self.title.get().strip() or self.source_title,
                                          self.extra.get(),LANGS[self.lang.get()])
        self.subject=name
        preview=self.hints[:32]+('…' if len(self.hints)>32 else '')
        info='已截短，请精简补词' if limited else '可随时改，下一段生效'
        self.hint.config(text=f'{name} · {preview or "按课名匹配，补词用逗号隔开"}  |  {info}')

    def refresh_apps(self):
        old=self.pick.get()
        previous=self.apps.get(old)
        try:
            self.apps=audio_apps()
        except (OSError,subprocess.SubprocessError) as e:
            self.status.config(text='应用列表读取失败，请重试。'+str(e)[:35])
            return
        self.pick.config(values=[SYSTEM,*self.apps])
        if old!=SYSTEM:
            self.pick.set(next((k for k,v in self.apps.items() if v==previous),'请重新选择应用'))
        self.source_changed()

    def source_changed(self,event=None):
        name=self.pick.get()
        if name==SYSTEM:msg='直播会收录默认输出设备上的所有声音'
        elif name in self.apps:msg='仅录 '+self.apps[name][2]+' · 不含其他独立应用'
        else:msg='原应用已退出，请重新选择'
        self.device.config(text='  '+msg)

    def open(self):
        try:
            self.base.mkdir(parents=True,exist_ok=True)
            os.startfile(str(self.folder if not self.active and self.folder.exists() else self.base))
        except OSError as e: messagebox.showerror('打开失败',str(e))

    def choose_folder(self):
        selected=filedialog.askdirectory(title='选择保存位置（其下按课程分类）',
            initialdir=str(self.base if self.base.exists() else HOME/'Desktop'))
        if selected:
            self.base=Path(selected)
            self.destination.set(str(self.base))
            self.folder=self.base
            self.review.config(state='disabled')
            self.status.config(text='下一次转写将保存到所选位置下的课程分类目录')

    def copy_review(self):
        prompt=(f'请校对这次课程转写「{self.folder/"文稿.md"}」。'
                '先通读原稿，结合时间戳、同目录音频和已有课件核对术语、数字、公式及成立条件。'
                '保留原始转写和音频。把确认有用的新增内容融入对应的现有电子笔记，避免重复，'
                '不要修改手写笔记、计划和掌握状态。无法确认的内容列出时间戳，不猜测。'
                '若未找到明确对应的笔记，先告诉我。')
        self.r.clipboard_clear()
        self.r.clipboard_append(prompt)
        self.status.config(text='已复制文稿路径和校对要求，粘贴到 Codex 对话即可。')

    def select(self):
        path=filedialog.askopenfilename(filetypes=[('音视频','*.mp4 *.mp3 *.wav *.m4a *.mkv *.webm *.mov *.flac *.aac *.wma *.ogg *.ts'),('所有文件','*.*')])
        if path:self.start(Path(path))

    def start(self,path):
        target=None
        if path is None and self.pick.get()!=SYSTEM:
            target=self.apps.get(self.pick.get())
            if not target:
                messagebox.showwarning('请选择音源','请刷新应用列表并重新选择要录制的应用。')
                return
        title=self.title.get().strip() or (path.stem if path else '直播回放')
        self.source_title=path.stem if path else ''
        self.refresh()
        lang=LANGS[self.lang.get()]
        if lang is None and self.subject=='英语课':
            lang='mixed'
        self.session=Session(self.base/self.group.get(),title)
        self.session.target=target
        self.folder=self.session.folder
        self.active=True
        self.is_live=path is None
        self.elapsed=0
        self.last_title=''
        self.signal=threading.Event()
        self.close_after=False
        self.heard=time.monotonic()
        self.device.config(text='  正在连接 '+(target[2] if target else '默认输出…'))
        self.status.config(text='正在准备…')
        if path:self.device.config(text='  本地文件 · '+path.name[:32])
        self.box.config(state='normal')
        self.box.delete('1.0','end')
        self.box.config(state='disabled')
        for x in (self.live,self.file,self.lang,self.group,self.title,self.choose,self.review,self.pick,self.reload):x.config(state='disabled')
        for x in (self.pause,self.end,self.drop):x.config(state='normal')
        def work():
            try:
                n=run(self.folder,title,path,lang,self.signal,lambda k,v:self.q.put((k,v)),lambda:self.hints,self.session)
                self.q.put(('end',f'已保存 {n} 条字幕' if n else '未识别到语音，请检查声音输出和音频文件'))
            except Exception as e:
                self.q.put(('error',str(e)))
        threading.Thread(target=work).start()

    def toggle_pause(self):
        if self.session.pause.is_set():
            self.session.pause.clear()
            self.heard=time.monotonic()
            self.pause.config(text='暂停')
            self.status.config(text='已继续')
        else:
            self.session.pause.set()
            self.pause.config(text='继续')
            self.level['value']=0
            self.status.config(text='已暂停 · 暂停前的音频仍可继续出字')

    def cancel(self):
        self.asking=True
        try:
            if messagebox.askyesno('停止不保存','确认丢弃本次暂存的音频、文稿和字幕？\n原始导入文件和以前的记录会保留。',default='no'):
                self.session.discard.set()
                self.stop()
        finally:self.asking=False

    def stop(self):
        self.signal.set()
        for x in (self.pause,self.end,self.drop):x.config(state='disabled')
        self.status.config(text='正在丢弃本次转写…' if self.session.discard.is_set() else '正在处理剩余音频，请稍候…')

    def close(self):
        if not self.active:self.r.destroy()
        elif self.signal.is_set(): self.close_after=True
        else:
            self.asking=True
            try:
                yes=messagebox.askyesnocancel('结束转写','是否保存本次转写后退出？\n是：停止并保存\n否：丢弃本次音频、文稿和字幕\n取消：返回',default='cancel')
                if yes is not None:
                    if not yes:self.session.discard.set()
                    self.close_after=True
                    self.stop()
            finally:self.asking=False

    def update_title(self):
        if self.signal.is_set():
            state='正在结束'
        elif self.session.pause.is_set():
            state='已暂停'
        elif not self.is_live:
            state='文件转写中'
        elif time.monotonic()-self.heard>5:
            state='未检测到声音'
        else:
            state='录制中'
        title=f'{state}  {stamp(self.elapsed)[:8]}  ·  课程转写'
        if title!=self.last_title:
            self.r.title(title)
            self.last_title=title

    def tick(self):
        while not self.asking and not self.q.empty():
            k,v=self.q.get()
            if k not in ('error','end') and self.session.discard.is_set(): continue
            if k in ('level','progress','donepart') and self.session.pause.is_set(): continue
            if k=='device':
                self.name=v
                if not self.session.pause.is_set() and not self.signal.is_set():
                    self.status.config(text='正在采集，首批文字需等待模型加载…')
            elif k=='level':
                self.elapsed+=.2
                self.level['value']=min(100,450*v)
                if v>.0005:self.heard=time.monotonic()
                self.device.config(text='  '+self.name+('  ·  未检测到声音，请检查播放设备' if time.monotonic()-self.heard>5 else ''))
            elif k in ('progress','donepart') and not self.signal.is_set():
                if not self.is_live and k=='donepart': self.elapsed=v[0]
                self.status.config(text=('已保存音频  ' if k=='progress' else '已转写至  ')+stamp(v[0])[:8]+f'    ·    排队 {v[1]} 段')
            elif k=='text':
                self.box.config(state='normal')
                self.box.insert('end',v+'\n')
                self.box.see('end')
                self.box.config(state='disabled')
            elif k in ('end','error'):
                self.active=False
                self.r.title(self.caption)
                try:
                    saved=self.session.finish()
                    self.folder=saved or self.base
                    if self.session.discard.is_set():
                        self.box.config(state='normal')
                        self.box.delete('1.0','end')
                        self.box.config(state='disabled')
                        k,v='end','已丢弃本次转写，没有保存'
                    elif saved and (saved/'文稿.txt').exists() and (saved/'文稿.txt').stat().st_size:
                        self.review.config(state='normal')
                except Exception as e:
                    k,v='error',f'{e}\n请检查暂存目录 {self.folder}'
                self.level['value']=0
                self.status.config(text=v if k=='end' else '转写中断，请检查设备或文件')
                self.device.config(text='  已停止' if self.session.discard.is_set() else '  点击「打开文稿目录」查看本次结果')
                for x in (self.live,self.file,self.title,self.terms,self.choose,self.reload):x.config(state='normal')
                for x in (self.group,self.lang,self.pick):x.config(state='readonly')
                self.pause.config(text='暂停')
                for x in (self.pause,self.end,self.drop):x.config(state='disabled')
                if k=='error':messagebox.showerror('转写中断',v)
                elif self.close_after:
                    self.r.destroy()
                    return
        if self.active:self.update_title()
        self.r.after(100,self.tick)

if __name__=='__main__':
    ctypes.windll.user32.SetProcessDPIAware()
    root=tk.Tk()
    App(root)
    root.mainloop()



