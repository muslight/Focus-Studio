// Optional local LoudMax x64. No plugin binaries are distributed.
struct Loud {
 HMODULE lib=nullptr;
 Effect* e=nullptr;
 bool started=false,editor=false,managed=false;
 HWND parent=nullptr;
 int requestedW=0,requestedH=0;
 float a[2][512]{},b[2][512]{};
 int sr=48000;
 static inline thread_local int current=48000;
 static intptr_t callback(Effect* e,int op,int i,intptr_t n,void* p,float v){
  if(op==15 && e && e->user){
   auto l=static_cast<Loud*>(e->user);
   if(i>=100 && i<=2500 && n>=40 && n<=1400){
    l->requestedW=i;l->requestedH=int(n);return 1;
   }
  }
  if(op==37 && p && !strcmp((const char*)p,"sizeWindow"))return 1;
  if(op==16)return current;
  if(op==17)return 512;
  return host(e,op,i,n,p,v);
 }
 intptr_t call(int op,int i=0,intptr_t n=0,void* p=nullptr,float v=0){
  current=sr;return e->dispatch(e,op,i,n,p,v);
 }
 ~Loud(){
  closeEditor();
  if(e){if(started){call(72);call(12);}call(1);}
  if(lib)FreeLibrary(lib);
 }
 bool open(const wchar_t* path,int rate){
  sr=current=rate;
  auto f=CreateFileW(path,GENERIC_READ,FILE_SHARE_READ,nullptr,OPEN_EXISTING,FILE_ATTRIBUTE_NORMAL,nullptr);
  if(f==INVALID_HANDLE_VALUE)return false;
  if(verified(f,"FBC6783043C06F36AC4B5B5A4CB1AE90E0EE19BBD91FAD0CE4AD456EF51BB012"))
   lib=LoadLibraryExW(path,nullptr,LOAD_LIBRARY_SEARCH_SYSTEM32);
  CloseHandle(f);
  if(!lib)return false;
  auto main=reinterpret_cast<Effect*(*)(Dispatch)>(GetProcAddress(lib,"VSTPluginMain"));
  if(!main)return false;
  auto plugin=main(callback);
  if(!plugin||plugin->magic!=0x56737450||!plugin->dispatch)return false;
  e=plugin;e->user=this;call(0);
  if(e->id!=1281641848||e->params!=5||e->in!=2||e->out!=2||!e->replace||!e->get||!e->set)return false;
  call(10,0,0,nullptr,float(sr));call(11,0,512);
  return true;
 }

 void closeEditor(){
  if(editor){editor=false;call(15);parent=nullptr;}
 }
 bool openEditor(HWND window){
  if(!IsWindow(window)||!(e->flags&1))return false;
  parent=window;editor=true;call(14,0,0,window);
  return true;
 }
 bool size(int* dims){
  struct Rect {short top,left,bottom,right;};
  Rect* rect=nullptr;
  if(editor)call(19);
  call(13,0,0,&rect);
  if(rect){
   dims[0]=rect->right-rect->left;dims[1]=rect->bottom-rect->top;
  }
  if(requestedW>0){dims[0]=requestedW;dims[1]=requestedH;}
  return dims[0]>=100&&dims[1]>=40&&dims[0]<=2500&&dims[1]<=1400;
 }
 float lastTh=2,lastOut=2;
 void start(){
  call(12,0,1);call(71);started=true;
 }
 void process(Audio* data,int nc,double threshold,double output){
  current=sr;
  float th=float(1.+threshold/30),out=float(1.+output/30);
  if(!managed && lastTh!=th){e->set(e,0,th);lastTh=th;}
  if(!managed && lastOut!=out){e->set(e,1,out);lastOut=out;}
  float* input[]={a[0],a[1]},*result[]={b[0],b[1]};
  for(unsigned pos=0;pos<data->frames;pos+=512){
   unsigned n=std::min(512u,data->frames-pos);
   for(int c=0;c<2;c++)memcpy(a[c],data->data[c%nc]+pos,n*sizeof(float));
   e->replace(e,input,result,n);
   for(int c=0;c<nc;c++)for(unsigned i=0;i<n;i++)
    data->data[c][pos+i]=std::isfinite(b[c][i])?b[c][i]:0.f;
  }
 }
};
