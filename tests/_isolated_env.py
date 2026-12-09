import os,tempfile
temporary=tempfile.TemporaryDirectory(prefix='agmath-tests-')
os.environ['AGMATH_HOME']=temporary.name
