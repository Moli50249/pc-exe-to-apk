#!/usr/bin/env node
"use strict";

// Decrypt payload files that use the CHESS001 container format:
//   8-byte magic "CHESS001" + 16-byte IV + AES-256-CTR ciphertext.
// Key is SHA-256(label || seed), or can be supplied directly with --key-hex.

const fs = require("node:fs");
const path = require("node:path");
const crypto = require("node:crypto");

const HEADER = 24;
const MAGIC = "CHESS001";

function parseBytes(value) {
  if (!value) return null;
  if (value.startsWith("[")) return Buffer.from(JSON.parse(value));
  if (value.includes(",")) return Buffer.from(value.split(",").map((v) => Number(v.trim())));
  return Buffer.from(value, "hex");
}

function parseArgs(argv) {
  if (argv.includes("--help") || argv.includes("-h")) {
    console.log(`Usage: node decrypt_chess001.js <payloadDir> <outDir> [options]
Options:
  --manifest <name>      Manifest filename in payload (default: index)
  --blob-field <name>    Manifest blob field (default: blob)
  --label <string>       Key derivation label (default: Chess desktop asset store v1\\u0000)
  --key-hex <hex>        Use a 32-byte AES key directly
  --seed-hex <hex>       Derive key from this seed
  --enc-hex <hex>        XOR-enc array; use with --xor-hex
  --xor-hex <hex>        XOR-xor array; use with --enc-hex`);
    process.exit(0);
  }
  const args = { manifest: "index", blobField: "blob", label: "Chess desktop asset store v1\\u0000" };
  for (let i = 2; i < argv.length; i++) {
    const a = argv[i];
    if (a === "--manifest") args.manifest = argv[++i];
    else if (a === "--blob-field") args.blobField = argv[++i];
    else if (a === "--label") args.label = argv[++i];
    else if (a === "--key-hex") args.keyHex = argv[++i];
    else if (a === "--seed-hex") args.seedHex = argv[++i];
    else if (a === "--enc-hex") args.encHex = argv[++i];
    else if (a === "--xor-hex") args.xorHex = argv[++i];
    else if (!a.startsWith("--") && args.payload === undefined) args.payload = a;
    else if (!a.startsWith("--") && args.out === undefined) args.out = a;
    else throw new Error("Unknown argument: " + a);
  }
  if (!args.payload || !args.out) {
    throw new Error("Usage: node decrypt_chess001.js <payloadDir> <outDir> [--key-hex ... | --seed-hex ... | --enc-hex ... --xor-hex ...]");
  }
  return args;
}

function buildKey(args) {
  if (args.keyHex) {
    const key = Buffer.from(args.keyHex, "hex");
    if (key.length !== 32) throw new Error("--key-hex must be 64 hex chars (32 bytes)");
    return key;
  }

  let seed = parseBytes(args.seedHex);
  if (!seed) {
    const enc = parseBytes(args.encHex);
    const xor = parseBytes(args.xorHex);
    if (!enc || !xor || enc.length !== xor.length) {
      throw new Error("Provide --seed-hex, or both --enc-hex and --xor-hex with equal length");
    }
    seed = Buffer.from(enc.map((v, i) => v ^ xor[i]));
  }

  const label = args.label.replace(/\\u0000/g, "\0");
  return crypto.createHash("sha256").update(label).update(seed).digest();
}

function decryptFile(file, key) {
  const data = fs.readFileSync(file);
  if (data.length < HEADER || data.toString("ascii", 0, 8) !== MAGIC) {
    throw new Error("Bad CHESS001 header: " + file);
  }
  const iv = data.subarray(8, HEADER);
  const decipher = crypto.createDecipheriv("aes-256-ctr", key, iv);
  return Buffer.concat([decipher.update(data.subarray(HEADER)), decipher.final()]);
}

function main() {
  const args = parseArgs(process.argv);
  const payload = path.resolve(args.payload);
  const out = path.resolve(args.out);
  const key = buildKey(args);

  const manifestPath = path.join(payload, args.manifest);
  const manifest = JSON.parse(decryptFile(manifestPath, key).toString("utf8"));
  const entries = Object.entries(manifest);
  console.log("manifest entries:", entries.length);

  fs.mkdirSync(out, { recursive: true });
  let written = 0;

  for (const [name, entry] of entries) {
    const blob = typeof entry === "string" ? entry : entry && entry[args.blobField];
    if (!blob) throw new Error("No blob field for manifest entry: " + name);

    const src = path.resolve(payload, blob);
    const dest = path.resolve(out, name);
    if (!dest.startsWith(out + path.sep) && dest !== out) {
      throw new Error("Manifest entry escapes output directory: " + name);
    }

    const data = decryptFile(src, key);
    fs.mkdirSync(path.dirname(dest), { recursive: true });
    fs.writeFileSync(dest, data);
    written++;
  }

  console.log("written:", written);
}

try {
  main();
} catch (err) {
  console.error("ERROR:", err.message);
  process.exit(1);
}
