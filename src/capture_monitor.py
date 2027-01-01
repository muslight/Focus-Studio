"""Local Focus Capture monitoring policy, using the same native LocalVoice DSP.
No Windows device registration, VAC, or separate capture stream is needed.
The fast mode masks buffering effects without changing the saved profile.
"""
import ctypes as C
MODES=('Системный APO','Проверка — быстрый режим','Проверка — полный режим')
def is_virtual_route(name):
    s=name.casefold()
    return ('focus capture' in s or 'nvidia broadcast' in s or 'virtual audio cable' in s or 'virtual audio cab' in s or
            ('cable' in s and ('input' in s or 'vb-audio' in s)) or any(x in s for x in ('stereo mix','стерео микшер','стереомикшер','loopback','what u hear','what you hear')))
def effective_settings(settings,fast):
    if not fast:return settings
    result=(C.c_double*len(settings))(*settings)
    result[3]=0  # APO fast-mode policy: no lookahead declick
    if hasattr(settings,'fx'):
        result.fx=(C.c_double*len(settings.fx))(*settings.fx)
        result.fx[2]=0  # hard limiter has lookahead
        result.fx[3]=0  # no external latency-producing limiter
    return result
