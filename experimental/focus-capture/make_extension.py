"""Generate a device-specific extension source for a reviewed capture topology. No install."""
import argparse,pathlib,re,uuid
p=argparse.ArgumentParser()
p.add_argument('--hardware-id',required=True,help='Exact hardware ID of the MEDIA devnode, not an endpoint ID')
p.add_argument('--capture-topology-reference',required=True,help='Reviewed exact existing capture KS topology reference; not guessed')
p.add_argument('--association-guid',required=True,help='Existing capture endpoint association GUID')
p.add_argument('--extension-id',required=True,help='Unique, persistent Windows extension UUID for the hardware model')
p.add_argument('--out',required=True,type=pathlib.Path)
a=p.parse_args()
if not re.fullmatch(r'[A-Za-z0-9_&\\.#{}\-]+',a.hardware_id) or not re.fullmatch(r'[A-Za-z0-9_.\-]+',a.capture_topology_reference):p.error('Invalid identifier')
s=(pathlib.Path(__file__).parent/'FocusCaptureExtension.inf.in').read_text('utf8')
for key,v in {'HARDWARE_ID':a.hardware_id,'TOPOLOGY_REFERENCE':a.capture_topology_reference,'ASSOCIATION':'{'+str(uuid.UUID(a.association_guid)).upper()+'}','EXTENSION_ID':'{'+str(uuid.UUID(a.extension_id)).upper()+'}'}.items():s=s.replace('@@'+key+'@@',v)
a.out.write_text(s,'utf8')
print('Source only; validate, sign and test on exact reviewed hardware. Never install an unreviewed extension.')
