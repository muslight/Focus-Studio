"""Local Focus Capture monitoring policy, using the same native LocalVoice DSP.
No Windows device registration, VAC, or separate capture stream is needed.
The fast mode masks buffering effects without changing the saved profile.
"""
import ctypes as C
MODES=('Обычный Focus / VAC','Focus Capture — быстрый','Focus Capture — полный')
def is_virtual_route(name):
    s=name.casefold()
    return ('virtual audio cable' in s or 'virtual audio cab' in s or
            ('cable' in s and ('input' in s or 'vb-audio' in s)))
def effective_settings(settings,fast):
    if not fast:return settings
    result=(C.c_double*len(settings))(*settings)
    result[3]=0  # APO fast-mode policy: no lookahead declick
    if hasattr(settings,'fx'):
        result.fx=(C.c_double*len(settings.fx))(*settings.fx)
        result.fx[2]=0  # hard limiter has lookahead
        result.fx[3]=0  # no external latency-producing limiter
    return result
