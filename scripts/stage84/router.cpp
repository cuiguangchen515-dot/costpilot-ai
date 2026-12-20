// Bounded through-via router. Grid cells are 0.125 mm. No microvias or buried vias.
#include <algorithm>
#include <array>
#include <cmath>
#include <iostream>
#include <map>
#include <queue>
#include <set>
#include <stdexcept>
#include <string>
#include <tuple>
#include <vector>
using namespace std;
struct Pad{string net;double x,y,w,h;int i;};
int W,H,N,L;
vector<Pad> pads;
vector<int> wire,drill,linked;
vector<array<int,3>> tracks;
vector<array<int,2>> vias;
int idx(int x,int y){return y*W+x;}
int x(int i){return i%W;}
int y(int i){return i%N/W;}
int z(int i){return i/N;}
int len(int a,int b){return (int)round(10*hypot(x(a)-x(b),y(a)-y(b)));}
void mask(int i,double w,double h,double radius,vector<int>& v,int level,int owner,double dx=0,double dy=0){
 int r=int(max(w,h)+radius+2);
 for(int u=max(0,x(i)-r);u<=min(W-1,x(i)+r);u++)
 for(int t=max(0,y(i)-r);t<=min(H-1,y(i)+r);t++){
 double du=max(0.,abs(u-x(i)-dx)-w),dt=max(0.,abs(t-y(i)-dy)-h);
 if(du*du+dt*dt<radius*radius){
 int& b=v[idx(u,t)+level*N];if(!b)b=owner;else if(b!=owner)b=-1;
 }
 }
}
void via(int p,int n){
 p%=N;linked[p]=n;vias.push_back({p,n});
 mask(p,0,0,8.9,drill,0,-1);
 for(int i=0;i<L;i++)mask(p,0,0,6.25,wire,i,n);
}
void occupy(int i,int n){
 mask(i,0,0,3.8,wire,z(i),n);mask(i,0,0,6.25,drill,0,n);
}
bool pass(int i,int n){return !wire[i]||wire[i]==n;}
bool freevia(int i,int n){int b=drill[i%N];return !b||b==n;}
void path(vector<int> p,int n){
 int a=p.front(),last=0;
 for(size_t k=0;k<p.size();k++){
 int b=p[k];occupy(b,n);
 if(k+1==p.size()){if(a!=b)tracks.push_back({a,b,n});break;}
 int delta=p[k+1]-b;
 if(abs(delta)>=N){
 if(a!=b)tracks.push_back({a,b,n});
 if(!linked[b%N])via(b,n);a=p[k+1];last=0;
 }else{
 if(last&&delta!=last){tracks.push_back({a,b,n});a=b;}
 last=delta;
 }
 }
}
vector<int> route(int start,int dest,int n,int prefer){
 vector<int> g(N*L,100000000),prev(N*L,-1);
 priority_queue<pair<int,int>> q;
 g[start]=0;q.push({0,start});
 bool power=dest<0;
 auto relax=[&](int a,int b,int w){
  if(g[b]>g[a]+w){prev[b]=a;g[b]=g[a]+w;q.push({-g[b]-(power?0:len(b,dest)),b});}
 };
 while(!q.empty()){
 auto [f,a]=q.top();q.pop();
 if(-f>g[a]+(power?0:len(a,dest)))continue;
 if(a==dest||(power&&freevia(a,n))){
 vector<int> out;
 for(int b=a;b!=-1;b=prev[b])out.push_back(b);

 return out;
 }
 for(int dx=-1;dx<=1;dx++)for(int dy=-1;dy<=1;dy++){
 if(!dx&&!dy)continue;
 int u=x(a)+dx,v=y(a)+dy;
 if(u<9||v<9||u>=W-9||v>=H-9)continue;
 int b=idx(u,v)+z(a)*N;
 if(!pass(b,n))continue;
 int turn=prev[a]>=0&&a-prev[a]!=b-a?30:0;
 relax(a,b,(dx&&dy?14:10)+turn+(prefer>=0&&prefer!=z(a)?8:0));
 }
 if(!power&&(freevia(a,n)||linked[a%N]==n))for(int i=0;i<L;i++){
 int b=i*N+a%N;
 if(i!=z(a)&&pass(b,n))relax(a,b,260);
 }
 }
 throw runtime_error("unrouted "+to_string(n)+" from "+to_string(x(start))+","+to_string(y(start)));
}
int main(){
 int count;cin>>W>>H>>L>>count;W*=8;H*=8;N=W*H;
 wire.assign(N*L,0);drill.assign(N,0);linked.assign(N,0);
 map<string,int> groups;vector<string> names={"-"};
 map<int,vector<int>> nodes;
 while(count--){
 Pad p;cin>>p.net>>p.x>>p.y>>p.w>>p.h;
 if(!groups.count(p.net)){groups[p.net]=names.size();names.push_back(p.net);}
 int n=groups[p.net];p.x*=8;p.y*=8;p.i=idx(lround(p.x),lround(p.y));
 nodes[n].push_back(p.i);pads.push_back(p);
 mask(p.i,p.w*4,p.h*4,2.97,wire,0,n,p.x-x(p.i),p.y-y(p.i));
 mask(p.i,p.w*4,p.h*4,5.5,drill,0,-1,p.x-x(p.i),p.y-y(p.i));
 }
 for(auto p:pads)if(p.net=="GND"||p.net=="VCC"){
 int n=groups[p.net];auto q=route(p.i,-1,n,-1);via(q.front(),n);path(q,n);
 }
 for(auto p:pads)if(p.net=="SCL"||p.net=="SDA"||p.net=="ALERT"){
 int n=groups[p.net];auto q=route(p.i,-1,n,-1);for(auto a:q)occupy(a,n);
 int pt=q.front();mask(pt,0,0,8.9,drill,0,n);for(int j=0;j<L;j++)mask(pt,0,0,6.25,wire,j,n);
 }
 vector<array<int,4>> edges;
 for(auto [n,v]:nodes){
 if(names[n]=="GND"||names[n]=="VCC")continue;
 if(v.size()<2)throw runtime_error("singleton "+names[n]);
 vector<int> tree={v.back()};v.pop_back();
 while(v.size()){
 int best=1000000,s=0,t=0;
 for(int a:tree)for(int b:v)if(len(a,b)<best){best=len(a,b);s=a;t=b;}
 edges.push_back({names[n]=="ALERT"?best-5000:best,n,s,t});tree.push_back(t);v.erase(find(v.begin(),v.end(),t));
 }
 }
 sort(edges.begin(),edges.end());
 for(auto [w,n,s,t]:edges){
 int prefer=L==3&&w>650&&names[n]!="SCL"?1:-1;
 try{path(route(s,t,n,prefer),n);}catch(exception& e){cerr<<names[n]<<" "<<e.what()<<" dest "<<x(t)<<","<<y(t)<<" start block "<<wire[s]<<" end block "<<wire[t]<<endl;return 2;}
 }
 for(auto [a,b,n]:tracks)cout<<"T "<<names[n]<<" "<<z(a)<<" "<<x(a)<<" "<<y(a)<<" "<<x(b)<<" "<<y(b)<<"\n";
 for(auto [a,n]:vias)cout<<"V "<<names[n]<<" "<<x(a)<<" "<<y(a)<<"\n";
}
