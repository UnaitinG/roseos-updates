"""OpenPGP verification smoke test: disposable in-memory key, no secret saved.
Uses synthetic OpenPGP packets solely for testing the verifier in a sandbox
without Unix sockets for gpg-agent. Not a production signing implementation.
"""
from pathlib import Path
import subprocess as sp
import tempfile
import tarfile
import io
import hashlib
import unittest
import sys
import time
import struct
import base64
from cryptography.hazmat.primitives.asymmetric import rsa,padding
from cryptography.hazmat.primitives import hashes
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import importlib
verify = importlib.import_module("verify-release").verify

def packet(tag, body):
    return bytes([0xc0|tag,255])+struct.pack(">I",len(body))+body

def mpi(number):
    return struct.pack(">H", number.bit_length())+number.to_bytes((number.bit_length()+7)//8,"big")

def subpacket(tag, data):
    return bytes([1+len(data),tag])+data

class TemporarySigner:
    def __init__(self):
        self.key=rsa.generate_private_key(public_exponent=65537,key_size=2048)
        n=self.key.public_key().public_numbers()
        self.now=struct.pack(">I",int(time.time()))
        self.body=b"\x04"+self.now+b"\x01"+mpi(n.n)+mpi(n.e)
        self.prefixed=b"\x99"+struct.pack(">H",len(self.body))+self.body
        self.fp=hashlib.sha1(self.prefixed).digest()
        uid=b"Ephemeral Test <test@example.invalid>"
        uidpref=b"\xb4"+struct.pack(">I",len(uid))+uid
        cert=self.sign(self.prefixed+uidpref,0x13)
        binary=packet(6,self.body)+packet(13,uid)+cert
        self.public=b"-----BEGIN PGP PUBLIC KEY BLOCK-----\n\n"+base64.encodebytes(binary)+b"-----END PGP PUBLIC KEY BLOCK-----\n"

    def sign(self,data,kind=0):
        hashed=subpacket(2,self.now)+subpacket(33,b"\x04"+self.fp)
        if kind==0x13:
            hashed+=subpacket(27,b"\x03")
        header=bytes([4,kind,1,8])+struct.pack(">H",len(hashed))+hashed
        unhashed=subpacket(16,self.fp[-8:])
        payload=data+header+b"\x04\xff"+struct.pack(">I",len(header))
        sig=self.key.sign(payload,padding.PKCS1v15(),hashes.SHA256())
        body=header+struct.pack(">H",len(unhashed))+unhashed+hashlib.sha256(payload).digest()[:2]+mpi(int.from_bytes(sig,"big"))
        return packet(2,body)

class ReleaseTest(unittest.TestCase):
    def test_signatures_and_tamper(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            signer=TemporarySigner()
            fp=signer.fp.hex().upper()
            keys=root/"keys"; keys.mkdir()
            site=root/"public"; site.mkdir()
            directory=site/"x86_64"; directory.mkdir()
            for d in (keys,site):
                (d/"fingerprint").write_text(fp+"\n")
                (d/"roseos-signing.asc").write_bytes(signer.public)
            filename="roseos-update-channel-5.0-1-any.pkg.tar.zst"
            pkg=directory/filename
            pkg.write_bytes(b"synthetic test content (not a real Arch package)")
            pkg_sig=signer.sign(pkg.read_bytes())
            Path(str(pkg)+".sig").write_bytes(pkg_sig)
            data=f"%NAME%\nroseos-update-channel\n\n%FILENAME%\n{filename}\n\n%ARCH%\nany\n\n%SHA256SUM%\n{hashlib.sha256(pkg.read_bytes()).hexdigest()}\n\n%PGPSIG%\n{base64.b64encode(pkg_sig).decode()}\n\n".encode()
            for db in ("roseos.db","roseos.files"):
                with tarfile.open(directory/db,"w:gz") as t:
                    member=tarfile.TarInfo("roseos-update-channel-5.0-1/desc")
                    member.size=len(data)
                    t.addfile(member,io.BytesIO(data))
            for path in (directory/"roseos.db",directory/"roseos.files"):
                Path(str(path)+".sig").write_bytes(signer.sign(path.read_bytes()))
            verify(site,keys)
            saved=pkg.read_bytes()
            pkg.write_bytes(b"tampered!")
            with self.assertRaises((ValueError,sp.CalledProcessError)):
                verify(site,keys)
            pkg.write_bytes(saved)
            sig=directory/"roseos.db.sig"
            signature=sig.read_bytes()
            sig.unlink()
            with self.assertRaises((ValueError,sp.CalledProcessError)):
                verify(site,keys)
            sig.write_bytes(signature)
            (keys/"fingerprint").write_text("0"*40)
            with self.assertRaises(ValueError):
                verify(site,keys)

if __name__=="__main__":
    unittest.main()
