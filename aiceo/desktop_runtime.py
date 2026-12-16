"""Fixed offline desktop program, executed inside the reviewed runner image only.
This program is also runnable with synthetic inputs on an operator test host.
Never attach to an inherited DISPLAY or arbitrary application.
"""
import base64,hashlib,io,json,os,select,subprocess,time,struct,socket,tempfile
from pathlib import Path

def main(input_path='/input/desktop.json'):
    from PIL import Image,ImageGrab
    from Xlib import X,XK,display
    from Xlib.ext import xtest
    import tkinter as tk
    spec=json.loads(Path(input_path).read_text(encoding='utf-8'))
    actions=spec['actions']
    authdir=tempfile.TemporaryDirectory(prefix='aiceo-xauth-');auth=Path(authdir.name)/'authority';cookie=os.urandom(16)
    def auth_record(family,address,number):
        return struct.pack('>H',family)+b''.join(struct.pack('>H',len(x))+x for x in (address,number,b'MIT-MAGIC-COOKIE-1',cookie))
    auth.write_bytes(auth_record(65535,b'',b''));auth.chmod(0o600);os.environ['XAUTHORITY']=str(auth)
    r,w=os.pipe()
    # New, dedicated X server. No TCP listener and no host display socket mount.
    server=subprocess.Popen(['/usr/bin/Xvfb','-displayfd',str(w),'-screen','0','640x360x24','-nolisten','tcp','-noreset','-auth',str(auth)],pass_fds=(w,),stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
    os.close(w);root=None;d=None
    try:
        if not select.select([r],[],[],5)[0]:raise RuntimeError('Desktop display unavailable')
        number=os.read(r,32).decode('ascii').strip()
        if not number.isdigit():raise RuntimeError('Invalid X server display')
        name=':'+number;os.environ['DISPLAY']=name
        auth.write_bytes(auth_record(256,socket.gethostname().encode(),number.encode()))
        d=display.Display(name)
        root=tk.Tk(screenName=name);root.title('AI-CEO Offline Notes');root.overrideredirect(True);root.geometry('640x360+0+0');root.configure(bg='white')
        tk.Label(root,text='AI-CEO Offline Notes',font=('DejaVu Sans',20),bg='white',fg='black').place(x=22,y=24)
        tk.Label(root,text='Local scratchpad - no files or network',font=('DejaVu Sans',11),bg='white').place(x=24,y=74)
        entry=tk.Entry(root,font=('DejaVu Sans',16),width=42);entry.place(x=24,y=125,width=580,height=42)
        status=tk.Label(root,text='Not saved',font=('DejaVu Sans',12),bg='white');status.place(x=24,y=240)
        tk.Button(root,text='Mark reviewed',command=lambda:status.config(text='Reviewed locally')).place(x=24,y=185,width=160,height=36)
        root.update();entry.focus_force();root.update();entry.configure(insertontime=0);root.update()
        d.create_resource_object('window',entry.winfo_id()).set_input_focus(X.RevertToParent,X.CurrentTime);d.sync();root.update()
        # Verify fixed screen size and that keyboard focus stays in this app's window tree.
        def guard():
            root.update();screen=d.screen();f=d.get_input_focus().focus
            wid=root.winfo_id();inside=False
            for _ in range(10):
                if not hasattr(f,'id'):break
                if f.id==wid:inside=True;break
                if f.id==screen.root.id:break
                f=f.query_tree().parent
            if not inside or screen.width_in_pixels!=640 or screen.height_in_pixels!=360 or root.winfo_geometry()!='640x360+0+0' or root.title()!='AI-CEO Offline Notes':raise RuntimeError('Unexpected desktop window or focus')
        def capture():
            guard();im=ImageGrab.grab(xdisplay=name)
            if im.size!=(640,360):raise RuntimeError('Unexpected capture size')
            im=im.convert('L').resize((320,180),Image.Resampling.NEAREST).quantize(colors=4)
            b=io.BytesIO();im.save(b,format='PNG',optimize=True);raw=b.getvalue()
            if len(raw)>3900:raise RuntimeError('Screenshot exceeds transport budget')
            return raw
        def pulse():
            d.sync()
            for _ in range(3):root.update();time.sleep(.02)
            guard()
        def key(symbol,shift=False):
            code=d.keysym_to_keycode(XK.string_to_keysym(symbol));s=d.keysym_to_keycode(XK.string_to_keysym('Shift_L'))
            if not code:raise RuntimeError('Unsupported keyboard mapping')
            if shift:xtest.fake_input(d,X.KeyPress,s)
            xtest.fake_input(d,X.KeyPress,code);xtest.fake_input(d,X.KeyRelease,code)
            if shift:xtest.fake_input(d,X.KeyRelease,s)
            pulse()
        initial=capture();previous=initial;steps=[]
        for i,a in enumerate(actions):
            if capture()!=previous:raise RuntimeError('Desktop changed since previous observation')
            kind=a['kind']
            if kind=='click':
                xtest.fake_input(d,X.MotionNotify,x=a['x'],y=a['y']);xtest.fake_input(d,X.ButtonPress,1);xtest.fake_input(d,X.ButtonRelease,1);pulse()
            elif kind=='key':key(a['key'])
            elif kind=='type':
                for ch in a['text']:
                    sym={' ':'space','.':'period',',':'comma','-':'minus'}.get(ch,ch.lower());key(sym,ch.isupper())
            elif kind!='observe':raise RuntimeError('Invalid action')
            current=capture();steps.append({'index':i,'kind':kind,'before':hashlib.sha256(previous).hexdigest(),'after':hashlib.sha256(current).hexdigest()});previous=current
        print(json.dumps({'application':'offline_notes','viewport':[640,360],'steps':steps,'initial_png':base64.b64encode(initial).decode('ascii'),'final_png':base64.b64encode(previous).decode('ascii'),'text':entry.get()[:160]},separators=(',',':')))
    finally:
        os.close(r)
        try:
            if root is not None:root.destroy()
        finally:
            try:
                if d is not None:d.close()
            finally:
                server.terminate()
                try:server.wait(timeout=3)
                except subprocess.TimeoutExpired:server.kill();server.wait(timeout=3)
                finally:authdir.cleanup()

if __name__=='__main__':main()
