import importlib.metadata as md, pathlib
for d in md.distributions():
 if d.name.lower() in ('playwright','greenlet','pyee'):continue
 for f in d.files or []:
  if any(x in f.name.lower() for x in ('license','copying','notice','copyright')) and '.dist-info' in str(f):
   p=pathlib.Path('licenses')/d.name/f.name
   p.parent.mkdir(exist_ok=True,parents=True)
   p.write_bytes(d.locate_file(f).read_bytes())
