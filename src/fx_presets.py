"""Factory-style approximations and adapted settings from saved Audition racks.
All values below are editable Focus parameters, not Adobe DSP or plugin states.
"""
def factory(defaults):
    eq,mb,lim={},{},{}
    def curve(name,*bands,out=0,source='Focus'):
        a=defaults[4:41];a[0]=out
        for i in range(9):a[1+4*i]=0
        for i,f,g,q in bands:a[1+4*i:5+4*i]=[1,round(f),g,q]
        eq[name+'  ·  '+source]=a
    def rack(name,*bands,out=0):curve(name,*bands,out=out,source='из цепочки')
    curve('(По умолчанию)',(1,120,0,.707),(7,6000,0,.707))
    curve('Vocal Enhancer',(0,80,0,2),(3,270,-2,1.3),(5,3400,2.5,1.1),(7,8500,2,.707))
    curve('Generic High Pass',(0,80,0,2))
    curve('Generic Low Pass',(8,12000,0,2))
    curve('Bass Boost',(1,120,4,.707))
    curve('Treble Boost',(7,6000,4,.707))
    curve('Loudness Maximizer',(1,140,3,.707),(7,5600,3,.707),out=-2)
    curve('Old Time Radio',(0,360,0,2),(4,1600,4,1.4),(8,3900,0,2))
    curve('Telephone',(0,300,0,2),(4,1700,2,1.5),(8,3400,0,2))
    curve('Full Reset')
    # Shelf gain and peak gain: +/-48 dB. Stored frequencies are relative to Nyquist.
    # Round center frequencies and adapt slopes, bandwidth and output to Focus.
    rack('Радио (голос диктора)',(1,120,3,.707),(7,6000,6,.707))
    rack('Podcast Voice',(1,110,6,.707),(4,291.5,-3.03,1.5),(7,17458,13.89,.707),out=-1.95)
    rack('DeEss • мужской голос',(1,158,2.3,.707),(3,286.4,-2,2),(4,4114,1.5,.6))
    rack('DeEss • женский голос',(3,286.4,-2.6,2))
    rack('Hip Hop Vocal Chain',(1,110,6,.707),(4,291.5,-3.03,1.5),(5,1440,2,2),(7,20000,24,.707),out=-1.95)
    rack('Jump to Hyper-space',(0,50,0,2),(3,166,13.14,1),(7,4000,-10,.707),out=-1.95)
    rack('Karaoke Machine',(1,120,3,.707),(7,6000,6,.707),out=-1.95)
    rack('LP Restoration • Heavy',(1,120,3,.707),(3,310,-1.5,1),(7,6000,3,.707),out=-1.95)
    rack('Подводная речь',(0,34,0,2),(1,788,5.05,.707),(8,1012,0,2))
    def bands(name,th=(0,)*4,ratio=(2,)*4,g=(0,)*4,cross=(120,2000,10000),attack=(10,)*4,release=(100,)*4,out=0,source='Focus'):
        a=[*cross,out]
        for j in range(4):a.extend([th[j],g[j],ratio[j],attack[j],release[j],0,0])
        mb[name+'  ·  '+source]=a
    bands('(По умолчанию)')
    bands('Broadcast',(-26,-23,-25,-30),(2.3,2.6,2.6,3),(2,2,2,1),(120,2000,8500),(8,6,5,3),(140,110,100,95))
    bands('Classical Master',(-15,-13,-14,-17),(1.3,1.2,1.2,1.3),(0,0,0,1),attack=(40,36,28,21),release=(300,270,240,200))
    bands('Drums',(-20,-18,-20,-22),(3,3,2,2),(2,0,1,1),(110,700,6000),(30,24,16,10))
    bands('Enhance Highs',(-12,-12,-23,-26),g=(0,0,2,4),cross=(150,3000,8500))
    bands('Enhance Lows',(-22,-18,-12,-12),g=(4,1,0,0),cross=(160,600,5000))
    bands('Heavy Guitar',(-23,-21,-19,-24),(3,3,2,3),(1,-1,2,-2),(140,800,5400))
    bands('Hiss Reduction',(0,0,-36,-45),(1,1,2,4),(0,0,-2,-6),(200,5500,9500),(10,10,2,1))
    bands('Indie Lo-Fi',(-24,-21,-24,-25),(3,2,3,3),(-5,2,1,-7),(210,950,4800))
    bands('Kill the Harshness',(0,0,-28,-18),(1,1,3,1.6),(0,0,-2,0),(150,2500,6500),(10,10,3,5))
    bands('Pop Master',(-18,-16,-18,-21),(2,1.7,1.8,2),(2,1,1,2),(110,1400,8000))
    bands('Raise Vocals',(-18,-23,-24,-16),(1.5,1.7,1.8,1.5),(-1,2,3,0),(200,1200,5200))
    bands('Snare Chunk',(-15,-21,-20,-18),(2,3,2,2),(0,3,2,0),(140,500,4500),(20,28,17,8))
    bands('Tighter Bass',(-26,-19,0,0),(3.5,2,1,1),(1,0,0,0),(140,460,6000),(6,12,10,10))
    bands('Toy',(-24,-20,-23,-24),(3,2,2,3),(-15,-3,4,-6),(400,1500,6500))
    bands('Walkie Talkie',(-28,-28,-26,-30),(4,4,4,4),(-24,3,1,-24),(350,1500,3500))
    bands('Де-эссер',(0,0,-31,-30),(1,1,3.8,2.5),(0,0,0,0),(220,5000,9000),(10,10,1,1),(100,100,70,70))
    bands('Интернет-доставка',(-20,-19,-21,-24),(2,1.8,1.9,2),(1,1,1,1),(120,1800,7800))
    bands('Полный сброс',ratio=(1,)*4)
    bands('12',(-54,-46,-45,-32),(2.3,2.6,2.6,3),attack=(2,3,2.5,3),out=7,source='из цепочки')
    for name,cap,boost in [('(По умолчанию)',-.1,0),('Limit to −0.1 dB',-.1,6),('Limit to −1 dB',-1,6),('Limit to −3 dB',-3,6),('Limit to −6 dB',-6,6),('Heavy',-.1,12),('Light',-1,2)]:
        lim[name+'  ·  Focus']=[cap,boost,7,100,1,0]
    for name,cap,boost in [('Podcast Voice',-.1,0),('Радио (голос диктора)',-.1,2),('Clean Up and Level Voice Over',-.1,3),('DeEss • мужской голос',-.1,2),('DeEss • женский голос',-.1,2),('Hip Hop Vocal Chain',-.1,0),('Jump to Hyper-space',-3,3),('Karaoke Machine',-.1,3),('LP Restoration • Light',-.1,2),('Music Enhancer',-.1,0),('По телефону',-.1,3)]:
        lim[name+'  ·  из цепочки']=[cap,boost,7,100,1,0]
    return [eq,mb,lim]

