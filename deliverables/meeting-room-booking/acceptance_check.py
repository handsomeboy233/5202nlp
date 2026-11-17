import json,subprocess,sys,tempfile,re
from pathlib import Path
program='/workspace/meeting_room_booking.py'
checks=[]
with tempfile.TemporaryDirectory(prefix='booking-check-') as d:
 def run(args):
  r=subprocess.run([sys.executable,program,*args],cwd=d,capture_output=True,text=True)
  return {'args':args,'exit':r.returncode,'stdout':r.stdout,'stderr':r.stderr}
 init=run(['init','--seed']);checks.append({'name':'init_creates_db','passed':(Path(d)/'bookings.db').exists(),'evidence':init})
 room=run(['rooms','add','--name','ReviewRoom','--capacity','4','--location','Test']);checks.append({'name':'add_room','passed':room['exit']==0,'evidence':room})
 def book(date,start,end,title):return run(['book','--room','ReviewRoom','--date',date,'--start',start,'--end',end,'--by','reviewer','--title',title])
 first=book('2026-11-18','10:00','11:00','First');checks.append({'name':'first_booking','passed':first['exit']==0,'evidence':first})
 overlap=book('2026-11-18','10:30','11:30','Conflict');checks.append({'name':'overlap_rejected','passed':overlap['exit']!=0,'evidence':overlap})
 adjacent=book('2026-11-18','11:00','12:00','Adjacent');checks.append({'name':'adjacent_allowed','passed':adjacent['exit']==0,'evidence':adjacent})
 first_id=re.search(r'booked #(\d+)',first['stdout']).group(1) if first['exit']==0 else '-1';cancelled=run(['cancel','--id',first_id]);available=run(['availability','--date','2026-11-18','--room','ReviewRoom']);checks.append({'name':'cancellation_frees_slot','passed':cancelled['exit']==0 and '08:00-11:00' in available['stdout'],'evidence':[cancelled,available]})
 history=run(['bookings','list','--all']);checks.append({'name':'cancelled_history_retained','passed':'cancelled' in history['stdout'],'evidence':history})
 invalid=book('2026-1-02','10:00','11:00','Noncanonical');checks.append({'name':'noncanonical_date_rejected','passed':invalid['exit']!=0,'evidence':invalid})
import importlib.util,threading,types,contextlib,io
with tempfile.TemporaryDirectory(prefix='booking-race-') as d:
 spec=importlib.util.spec_from_file_location('booking_check',program);m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m);m.DB_PATH=str(Path(d)/'race.db')
 con=m.connect();con.execute("INSERT INTO rooms(name,capacity,location) VALUES('RaceRoom',4,'Test')");con.commit();con.close()
 barrier=threading.Barrier(2);original=m.overlapping
 def synchronized_overlap(*args):
  value=original(*args)
  try:barrier.wait(timeout=0.4)
  except threading.BrokenBarrierError:pass
  return value
 m.overlapping=synchronized_overlap
 outcomes=[]
 def book_race(n):
  con=m.connect()
  try:
   m.cmd_book(con,types.SimpleNamespace(room='RaceRoom',date='2026-11-18',start='10:00',end='11:00',by='race'+str(n),title='Concurrent'));outcomes.append('success')
  except SystemExit:outcomes.append('rejected')
  except Exception as e:outcomes.append(type(e).__name__)
  finally:con.close()
 with contextlib.redirect_stdout(io.StringIO()):
  threads=[threading.Thread(target=book_race,args=(n,)) for n in range(2)]
  for t in threads:t.start()
  for t in threads:t.join(timeout=7)
 con=m.connect();count=con.execute("SELECT count(*) FROM bookings WHERE status='confirmed'").fetchone()[0];con.close()
 checks.append({'name':'concurrent_double_booking_rejected','passed':count==1 and outcomes.count('success')==1,'evidence':{'confirmed':count,'outcomes':outcomes,'method':'synchronize overlap checks to expose stale-check race'}})
print(json.dumps({'checks':checks,'passed':sum(x['passed'] for x in checks),'total':len(checks)},ensure_ascii=False))

raise SystemExit(0 if all(c['passed'] for c in checks) else 1)
