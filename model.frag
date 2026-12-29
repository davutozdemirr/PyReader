#version 330
out vec4 rgba;
uniform vec2 res;
uniform float t;
uniform int model;
const float tau = 6.2831853;
const vec3 bg=vec3(17,26,41)/255.;
float sat(float a){return clamp(a,0.,1.);}
mat2 rot(float a){return mat2(cos(a),sin(a),-sin(a),cos(a));}
float box(vec3 p,vec3 b,float r){
    vec3 d=abs(p)-b+r;
    return min(max(max(d.x,d.y),d.z),0.)+length(max(d,0.))-r;
}
float tube(vec3 p,float r,float h,float bevel){
    vec2 d=abs(vec2(length(p.xz),p.y))-vec2(r,h)+bevel;
    return min(max(d.x,d.y),0.)+length(max(d,0.))-bevel;
}
float tor(vec3 p,float r,float s){return length(vec2(length(p.xz)-r,p.y))-s;}
void part(inout vec2 f,float d,float id){if(d < f.x) f=vec2(d,id);}
vec2 robot(vec3 p) {
    vec2 r=vec2(10,0);
    float wave=model==4 ? pow(.5-.5*cos(t),0.35) : 0.;
    p.y-=.085*sin(2.*t);
    p.xz=rot(.25+.055*sin(t))*p.xz;
    vec3 h=p-vec3(0,.48,0);
    h.xy=rot(-.055-.066*sin(t)-.14*wave)*h.xy;
    h.xz=rot(.08+.14*sin(t))*h.xz;
    h.yz=rot(.095+.07*cos(t*2.))*h.yz;
    vec3 a=h;
    a.x=abs(a.x);
    // antenna, hinge and status light
    vec3 ant=h-vec3(.51,.71,-.13);
    ant.xy=rot(.22)*ant.xy;
    part(r,tube(ant,.115,.055,.03),2.);
    part(r,tube(ant-vec3(0,.145,0),.037,.14,.01),6.);
    part(r,length(ant-vec3(0,.29,0))-.109,3.);
    part(r,length(ant-vec3(0,.304,0))-.101,4.);
    // ceramic shell and a recessed wraparound visor
    part(r,box(h,vec3(1.01,.683,.705),.51),1.);
    part(r,max(box(h,vec3(1.018,.691,.713),.51),abs(h.z+.18)-.034),2.);
    vec3 side=a.yxz-vec3(-.045,.995,-.015);
    part(r,tube(side,.347,.067,.033),2.);
    part(r,tube(side-vec3(0,.074,0),.285,.078,.041),3.);
    part(r,tube(side-vec3(0,.146,0),.184,.043,.032),1.);
    part(r,tor(side-vec3(0,.179,0),.128,.012),4.);
    vec3 v=h-vec3(0,-.012,.584);
    v.z+=.245*v.x*v.x+.24*v.y*v.y;
    part(r,box(v,vec3(.953,.563,.211),.205),6.);
    part(r,box(v-vec3(0,0,.018),vec3(.933,.546,.221),.218),5.);
    vec3 e=v;
    e.x=abs(e.x)-.412;
    e.y-=.026;
    float blink=pow(max(0.,cos(t-2.04)),130.);
    float eh=.177-.145*blink;
    if(wave>.4) e.y+=1.8*e.x*e.x-.065;
    part(r,box(e-vec3(0,0,.194),vec3(.082,eh,.071),min(eh,.071)),4.);
    vec3 m=v-vec3(0,-.18,.248);
    m.y-=2.34*m.x*m.x;
    part(r,box(m,vec3(.116,.022,.021),.02),4.);
    vec3 cheek=vec3(abs(v.x),v.yz)-vec3(.568,-.177,.228);
    part(r,box(cheek,vec3(.069,.018,.016),.014),3.);
    if(model==5) return r;
    part(r,tube(p-vec3(0,-.23,0),.34,.21,.02),2.);
    vec3 b=p-vec3(0,-.702,0);
    b.xz*=1.-.18*b.y;
    part(r,box(b,vec3(.585,.478,.475),.396),1.);
    part(r,tube(b+vec3(0,.434,0),.319,.069,.045),2.);
    part(r,tube(b+vec3(0,.492,0),.261,.049,.028),4.);
    vec3 core=b.xzy-vec3(0,.467,.035);
    part(r,tube(core,.188,.028,.015),2.);
    part(r,tube(core-vec3(0,.017,0),.145,.024,.012),3.);
    part(r,tor(core-vec3(0,.046,0),.092,.014),4.);
    // articulated arms
    float wr=p.x>0.?wave:0.;
    vec3 arm=vec3(abs(p.x),p.yz)-vec3(.645,-.503,0);
    part(r,length(arm)-.149,2.);
    arm.xy=rot(-.348-.092*cos(2.*t)-wr*(1.92+.38*sin(4.*t)))*arm.xy;
    arm.yz=rot(.24+wr*.24)*arm.yz;
    arm.y+=.268;
    part(r,box(arm,vec3(.169,.366,.204),.166),1.);
    part(r,box(arm-vec3(.0,.093,0),vec3(.176,.036,.207),.035),3.);
    return r;
}
vec2 modules(vec3 p) {
    vec2 f=vec2(10.,0.);
    p.xz=rot(.644+.14*sin(t))*p.xz;
    if(model==1) {
        // isometric cluster of process nodes
        p.y+=.056;
        part(f,box(p-vec3(.50,-.48,.50),vec3(.436),.096),10.);
        for(int i=0;i<3;i++){
            float fi=float(i);
            vec3 a=p-vec3(i==0?-.50:.5,i==2?.47:-.48,i==1?-.50:.50);
            a.y-=.084*sin(t+fi*2.094);
            float material=i==2?11.:(i==1?10.:3.);
            part(f,box(a,vec3(.436),.096),material);
            vec3 q=a;
            q.xz=abs(q.xz);
            part(f,box(q-vec3(0,-.164,0),vec3(.441,.026,.441),.026),i==2?3.:4.);
            part(f,box(vec3(abs(a.x-.179),a.y,a.z)-vec3(.077,.105,.432),vec3(.042,.042,.022),.022),4.);
        }
    }
    if(model==2) {
        for(int i=0;i<3;i++) {
            vec3 a=p;
            float fi=float(i)-1.;
            a.y-=fi*(.466+.069*sin(t))+.038*cos(t+fi);
            a.xz=rot(.064*fi*sin(t))*a.xz;
            part(f,box(a,vec3(.84,.165,.84),.111),float(7+i));
            part(f,box(a-vec3(0,.11,0),vec3(.812,.068,.812),.061),float(8+min(i,1)));
            vec3 led=a-vec3(-.47,0,.837);
            led.x=abs(abs(led.x)-.131);
            part(f,box(led,vec3(.048,.053,.023),.022),12.);
            if(i==2){
                vec3 mark=a.xzy-vec3(.0,.0,.174);
                mark.x=abs(mark.x);
                part(f,box(mark,vec3(.445,.376,.018),.017),8.);
                vec3 bus=mark-vec3(.159,0,.015);
                bus.y=abs(abs(bus.y)-.134);
                part(f,box(bus,vec3(.11,.038,.022),.016),12.);
            }
        }
    }
    if(model==3) {
        p.y+=.093;
        part(f,box(p,vec3(.806,.212,.806),.097),13.);
        part(f,box(p,vec3(.826,.041,.826),.04),15.);
        vec3 q=p;
        q.xz=abs(p.xz);
        if(q.z>q.x) q.xz=q.zx;
        q.z=abs(abs(q.z-.101)-.202);
        part(f,box(q-vec3(.897,-.109,0),vec3(.172,.049,.055),.027),16.);
        part(f,box(q-vec3(1.035,-.182,0),vec3(.056,.118,.055),.022),16.);
        part(f,box(q-vec3(.563,.216,0),vec3(.181,.01,.015),.009),15.);
        p.y-=.333+.051*sin(t);
        part(f,box(p,vec3(.532,.126,.532),.083),14.);
        part(f,box(p-vec3(0,.099,0),vec3(.454,.051,.454),.046),15.);
        part(f,box(p-vec3(0,.129,0),vec3(.398,.047,.398),.042),14.);
        part(f,box(p-vec3(0,.161,0),vec3(.231,.035,.231),.032),15.);
    }
    return f;
}
vec2 scene(vec3 p){if(model==0||model>=4)return robot(p);return modules(p);}
vec3 norm(vec3 p){
    vec2 h=vec2(.0013,-.0013);
    return normalize(h.xyy*scene(p+h.xyy).x+h.yyx*scene(p+h.yyx).x+h.yxy*scene(p+h.yxy).x+h.xxx*scene(p+h.xxx).x);
}
vec3 shade(vec3 p,vec3 d,int id) {
    vec3 n=norm(p);
    float occ=0.;
    for(int j=1;j<=4;j++){
        float r=float(j)*.068;
        occ+=max(0.,1.-scene(p+n*r).x/r)*.19;
    }
    vec3 base=vec3(.851,.902,.963);
    if(id==2)base=vec3(.075,.131,.233);
    if(id==3)base=vec3(.12,.419,.997);
    if(id==4)return vec3(.30,.95,1.);
    if(id==5)base=vec3(.023,.053,.113);
    if(id==6)base=vec3(.135,.226,.37);
    if(id==7)base=vec3(.27,.144,.69);
    if(id==8)base=vec3(.50,.281,.949);
    if(id==9)base=vec3(.751,.568,1.);
    if(id==10)base=vec3(.144,.281,.812);
    if(id==11)base=vec3(.351,.681,1.);
    if(id==12)return vec3(.973,.866,1.);
    if(id==13)base=vec3(.031,.29,.343);
    if(id==14)base=vec3(.019,.737,.673);
    if(id==15)return vec3(.456,1.,.926);
    if(id==16)base=vec3(.537,.967,.921);
    vec3 L=normalize(vec3(-.75,.98,.59));
    float ndl=sat(dot(n,L));
    float fres=pow(1.-sat(dot(n,-d)),3.);
    vec3 R=reflect(d,n);
    vec3 col=base*(vec3(.365,.469,.731)+vec3(.66,.59,.42)*ndl+.115*n.y);
    col+=base*.114*max(0.,n.y);
    col+=vec3(.26,.42,.87)*pow(sat(dot(n,normalize(vec3(.93,.63,-.64)))),3.);
    col+=vec3(.074,.27,.79)*sat(-n.y)*.54;
    if(id==5) {
        col+=vec3(.01,.04,.081)*sat(n.y+.3);
        col+=vec3(.019,.041,.074)*smoothstep(.425,.46,R.y);
        col+=vec3(.04,.31,.57)*.31*sat(1.-abs(p.y-.53)*3.)*sat(1.-abs(abs(p.x+.18)-.395)*5.);
    }
    col+=fres*vec3(.30,.56,.78);
    col+=vec3(.88,.96,1.)*pow(sat(dot(R,L)),55.)*(id==5?.19:.6);
    col+=vec3(.44,.77,1.)*pow(sat(dot(R,normalize(vec3(.56,.59,-.71)))),16.)*.667;
    col+=vec3(.72,.9,1.)*pow(sat(dot(R,normalize(vec3(-.81,.19,-.73)))),13.)*.42;
    col=col*(1.-occ*.91);
    return min(col,.841)+.159*(1.-exp(-max(col-.841,vec3(0.))*6.29));
}
vec3 platform(vec2 uv,vec3 o,vec3 d) {
    vec3 col=bg;
    vec2 v=uv/vec2(2.44,2.09);
    float a=sat(1.-dot(v,v));
    col+=vec3(.0,.083,.191)*a*a;
    vec2 g=(o+d*((-1.636-o.y)/d.y)).xz;
    float rr=length(g);
    float ang=atan(g.y,g.x);
    col+=vec3(0.,.27,.6)*exp(-rr*rr*2.5);
    col+=vec3(.02,.15,.32)*exp(-abs(rr-.89)*6.);
    col+=vec3(.024,.312,.689)*(1.-smoothstep(.009,.034,abs(rr-.88)));
    col+=vec3(.10,.521,.781)*(1.-smoothstep(.012,.032,abs(rr-1.23)))*step(.34,sin(3.*ang+t*2.));
    col+=vec3(.019,.139,.29)*(1.-smoothstep(.006,.024,abs(rr-1.463)));
    col+=vec3(.04,.28,.48)*(1.-smoothstep(.009,.025,abs(rr-1.587)))*step(.1,cos(ang*48.+t*2.));
    // subtle orbital sparks
    for(int i=0;i<12;i++){
        float fi=float(i);
        vec2 pos=vec2((1.37+.56*fract(fi*.43))*(i%2==0?-1.:1.),1.38*sin(fi*2.67)+.083*cos(t*2.+fi));
        float dist=length(uv-pos);
        col+=vec3(.18,.54,.91)*(.6+.35*sin(t*2.+fi))*(1.-smoothstep(.008,.017+.021*fract(fi*.67),dist)+.26*exp(-dist*21.));
    }
    return col;
}
void main() {
    vec2 st=(gl_FragCoord.xy-.5*res.xy)/res.y;
    bool bot=model==0||model>=4;
    float elevation=bot?.212:(model==3?.659:.496);
    vec2 uv=st*(bot?4.30:2.98);
    vec3 d=vec3(0.,-sin(elevation),-cos(elevation));
    vec3 o=vec3(uv.x,uv.y*cos(elevation),-uv.y*sin(elevation))-d*3.35;
    if(model==5) o=vec3(0,.5,0)+vec3(st*2.64,3.35);
    if(model==5)d=vec3(0,0,-1);
    vec3 c=bot?platform(uv,o,d):bg;
    float z=1.37;
    bool hit=false;
    for(int i=0;i<98;i++) {
        vec2 f=scene(o+z*d);
        if(f.x<.00095) {
            c=shade(o+z*d,d,int(f.y));hit=true;break;
        }
        z+=f.x*.77;
        if(z>5.52)break;
    }
    rgba=vec4(clamp(c,0.,1.),(model==5&&!hit)?0.:1.);
}
