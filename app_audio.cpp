#define NOMINMAX
#include <windows.h>
#include <mmdeviceapi.h>
#include <audioclient.h>
#include <audioclientactivationparams.h>
#include <audiopolicy.h>
#include <wrl.h>
#include <tlhelp32.h>
#include <cstdio>
#include <set>
#include <string>
#include <fcntl.h>
#include <io.h>
using namespace Microsoft::WRL;
#define CHECK(call) do { HRESULT h_=(call); if(FAILED(h_)){fprintf(stderr,"line %d HRESULT %08lx",__LINE__,h_);return 2;} }while(0)

struct Completion final : RuntimeClass<RuntimeClassFlags<ClassicCom>, IActivateAudioInterfaceCompletionHandler, FtmBase> {
    HANDLE ready=CreateEvent(nullptr,TRUE,FALSE,nullptr);
    ComPtr<IAudioClient> client;
    HRESULT result=E_FAIL;
    ~Completion(){CloseHandle(ready);}
    STDMETHOD(ActivateCompleted)(IActivateAudioInterfaceAsyncOperation* op) override {
        HRESULT hr;
        ComPtr<IUnknown> unk;
        result=op->GetActivateResult(&hr,&unk);
        if(SUCCEEDED(result)) result=FAILED(hr)?hr:unk.As(&client);
        SetEvent(ready);
        return S_OK;
    }
};

ULONGLONG born(HANDLE p){
    FILETIME a,b,c,d;
    if(!GetProcessTimes(p,&a,&b,&c,&d))return 0;
    return ((ULONGLONG)a.dwHighDateTime<<32)|a.dwLowDateTime;
}

int listApps(){
    std::set<DWORD> windows,sessions,active;
    EnumWindows([](HWND w, LPARAM param)->BOOL{
        if(IsWindowVisible(w)&&GetWindowTextLengthW(w)>0){
            DWORD pid=0;GetWindowThreadProcessId(w,&pid);
            reinterpret_cast<std::set<DWORD>*>(param)->insert(pid);
        }
        return TRUE;
    },(LPARAM)&windows);
    ComPtr<IMMDeviceEnumerator> dev;
    ComPtr<IMMDeviceCollection> devices;
    if(SUCCEEDED(CoCreateInstance(__uuidof(MMDeviceEnumerator),nullptr,CLSCTX_ALL,IID_PPV_ARGS(&dev))) &&
       SUCCEEDED(dev->EnumAudioEndpoints(eRender,DEVICE_STATE_ACTIVE,&devices))){
        UINT n=0;devices->GetCount(&n);
        for(UINT i=0;i<n;i++){
            ComPtr<IMMDevice> endpoint;
            ComPtr<IAudioSessionManager2> mgr;
            ComPtr<IAudioSessionEnumerator> list;
            if(FAILED(devices->Item(i,&endpoint)) ||
               FAILED(endpoint->Activate(__uuidof(IAudioSessionManager2),CLSCTX_ALL,nullptr,(void**)mgr.GetAddressOf())) ||
               FAILED(mgr->GetSessionEnumerator(&list)))continue;
            int count=0; list->GetCount(&count);
            for(int j=0;j<count;j++){
                ComPtr<IAudioSessionControl> ctl;
                ComPtr<IAudioSessionControl2> detail;
                DWORD pid=0;AudioSessionState state;
                if(SUCCEEDED(list->GetSession(j,&ctl)) && SUCCEEDED(ctl.As(&detail)) &&
                   SUCCEEDED(detail->GetProcessId(&pid)) && pid && SUCCEEDED(ctl->GetState(&state)) && state!=AudioSessionStateExpired){
                    sessions.insert(pid);
                    if(state==AudioSessionStateActive)active.insert(pid);
                }
            }
        }
    }
    HANDLE snap=CreateToolhelp32Snapshot(TH32CS_SNAPPROCESS,0);
    PROCESSENTRY32W entry={sizeof(entry)};
    if(Process32FirstW(snap,&entry))do{
        DWORD pid=entry.th32ProcessID;
        if(!windows.count(pid)&&!sessions.count(pid)&&_wcsicmp(entry.szExeFile,L"MuMuNxMain.exe"))continue;
        HANDLE p=OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION|SYNCHRONIZE,FALSE,pid);
        if(!p)continue;
        auto id=born(p);CloseHandle(p);
        char name[1100]={};
        WideCharToMultiByte(CP_UTF8,0,entry.szExeFile,-1,name,sizeof(name),nullptr,nullptr);
        if(id)printf("%lu\t%llu\t%d\t%s\n",pid,id,active.count(pid)?2:sessions.count(pid)?1:0,name);
    }while(Process32NextW(snap,&entry));
    CloseHandle(snap);return 0;
}

int main(int argc,char** argv){
    CHECK(CoInitializeEx(nullptr,COINIT_MULTITHREADED));
    if(argc==1)return listApps();
    if(argc!=3)return 1;
    DWORD pid=strtoul(argv[1],nullptr,10);
    HANDLE target=OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION|SYNCHRONIZE,FALSE,pid);
    if(!target||!born(target)||born(target)!=_strtoui64(argv[2],nullptr,10))return 3;
    AUDIOCLIENT_ACTIVATION_PARAMS cfg={};
    cfg.ActivationType=AUDIOCLIENT_ACTIVATION_TYPE_PROCESS_LOOPBACK;
    cfg.ProcessLoopbackParams.TargetProcessId=pid;
    cfg.ProcessLoopbackParams.ProcessLoopbackMode=PROCESS_LOOPBACK_MODE_INCLUDE_TARGET_PROCESS_TREE;
    PROPVARIANT arg={};arg.vt=VT_BLOB;
    arg.blob.cbSize=sizeof(cfg);arg.blob.pBlobData=(BYTE*)&cfg;
    auto callback=Make<Completion>();
    ComPtr<IActivateAudioInterfaceAsyncOperation> op;
    CHECK(ActivateAudioInterfaceAsync(VIRTUAL_AUDIO_DEVICE_PROCESS_LOOPBACK,__uuidof(IAudioClient),&arg,callback.Get(),&op));
    if(WaitForSingleObject(callback->ready,6000)!=WAIT_OBJECT_0)return 4;
    CHECK(callback->result);
    auto client=callback->client;
    WAVEFORMATEX fmt={WAVE_FORMAT_PCM,1,16000,32000,2,16,0};
    CHECK(client->Initialize(AUDCLNT_SHAREMODE_SHARED,AUDCLNT_STREAMFLAGS_LOOPBACK|AUDCLNT_STREAMFLAGS_AUTOCONVERTPCM,1000000,0,&fmt,nullptr));
    ComPtr<IAudioCaptureClient> reader;
    CHECK(client->GetService(IID_PPV_ARGS(&reader)));
    CHECK(client->Start());
    _setmode(_fileno(stdout),_O_BINARY);
    setvbuf(stdout,nullptr,_IONBF,0);
    if(fwrite("LIVE",1,4,stdout)!=4)return 5;
    while(WaitForSingleObject(target,6)==WAIT_TIMEOUT){
        UINT32 frames=0;CHECK(reader->GetNextPacketSize(&frames));
        while(frames){
            BYTE* data=nullptr;DWORD flags=0;
            CHECK(reader->GetBuffer(&data,&frames,&flags,nullptr,nullptr));
            std::string zero;
            if(flags&AUDCLNT_BUFFERFLAGS_SILENT){zero.resize(frames*2);data=(BYTE*)zero.data();}
            if(fwrite(data,2,frames,stdout)!=frames)return 5;
            CHECK(reader->ReleaseBuffer(frames));
            CHECK(reader->GetNextPacketSize(&frames));
        }
    }
    client->Stop();CloseHandle(target);return 3;
}
