// Cliente real do SPW e servidor real do SER. O caminho GATT abaixo substitui
// somente o rádio: não constitui evidência de pareamento ou hardware físico.
import assert from 'node:assert/strict';
import { spawn } from 'node:child_process';
import { mkdtemp, rm } from 'node:fs/promises';
import { tmpdir } from 'node:os';
import { resolve, dirname } from 'node:path';
import { fileURLToPath } from 'node:url';
import { createHash, randomUUID } from 'node:crypto';
import Ws from 'ws';
import { createServer } from 'vite';

// Load the real client with the same TypeScript and JSON resolution as the app.
const loader = await createServer({ configFile: false, server: { middlewareMode: true } });
let SerClient;
try {
  ({ SerClient } = await loader.ssrLoadModule('/src/lib/ser-client.ts'));
} finally {
  await loader.close();
}

const root = resolve(dirname(fileURLToPath(import.meta.url)), '../../..');
const port = Number(process.env.SER_TEST_PORT ?? 18769);
const base = `http://127.0.0.1:${port}`;
const url = `ws://127.0.0.1:${port}/simulation/gatt`;
const temporary = await mkdtemp(resolve(tmpdir(), 'robotvasf-ser-integration-'));
const pause = ms => new Promise(resolve => setTimeout(resolve, ms));
const python = process.env.SER_TEST_PYTHON ?? resolve(root, 'ser/.venv/bin/python');
globalThis.WebSocket = class extends Ws {
  constructor(address) { super(address, { origin: 'http://127.0.0.1:5173' }); }
};
const server = spawn(python, ['-B', '-m', 'uvicorn', '--app-dir', resolve(root, 'ser/src'),
  'main:app', '--host', '127.0.0.1', '--port', String(port)], {
  env: { ...process.env, ROBOTVASF_SER_MODE: 'simulation', ROBOTVASF_SER_ASSETS: resolve(temporary, 'assets') },
  stdio: ['ignore', 'ignore', 'pipe'],
});
let logs = '';
server.stderr.on('data', data => { logs += data; });
async function json(path, body) {
  const response = await fetch(base + path, body === undefined ? undefined : {
    method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body),
  });
  assert.ok(response.ok, `${path}: ${await response.clone().text()}`);
  return response.json();
}
async function until(predicate) {
  const deadline = Date.now() + 5000;
  while (Date.now() < deadline) { if (await predicate()) return; await pause(20); }
  throw Error('Condição não alcançada dentro de 5 segundos');
}

// Implementação das interfaces que o navegador fornece, transportando todos os
// quadros e confirmações pela simulação GATT do SER, sem simular respostas.
function virtualBluetooth() {
  const device = new EventTarget();
  const command = new EventTarget(), event = new EventTarget();
  let socket, listener;
  const wait = operation => new Promise((resolve, reject) => {
    const timer = setTimeout(() => { socket.off('message', receive); reject(Error(`Sem ${operation}`)); }, 5000);
    function receive(data) {
      const message = JSON.parse(data);
      if (message.operation === operation) { clearTimeout(timer); socket.off('message', receive); resolve(message); }
    }
    socket.on('message', receive);
  });
  device.gatt = {
    connected: false,
    async connect() {
      socket = new globalThis.WebSocket(url);
      await new Promise((resolve, reject) => { socket.once('open', resolve); socket.once('error', reject); });
      socket.once('close', () => { this.connected = false; device.dispatchEvent(new Event('gattserverdisconnected')); });
      const discovered = wait('discovered');
      socket.send(JSON.stringify({ operation: 'discover' }));
      const descriptor = await discovered;
      this.connected = true;
      listener = data => {
        const message = JSON.parse(data);
        if (message.operation === 'notification') {
          assert.equal(message.characteristic, descriptor.event);
          const bytes = Uint8Array.from(message.value);
          event.value = new DataView(bytes.buffer);
          event.dispatchEvent(new Event('characteristicvaluechanged'));
        }
      };
      socket.on('message', listener);
      command.writeValueWithResponse = async value => {
        const acknowledged = wait('write_ack');
        socket.send(JSON.stringify({ operation: 'write', characteristic: descriptor.command, value: [...value] }));
        await acknowledged;
      };
      event.startNotifications = async () => {
        const subscribed = wait('subscribed');
        socket.send(JSON.stringify({ operation: 'subscribe', characteristic: descriptor.event }));
        await subscribed;
        return event;
      };
      return { async getPrimaryService(uuid) {
        assert.equal(uuid, descriptor.service);
        return { async getCharacteristic(uuid) {
          assert.ok([descriptor.command, descriptor.event].includes(uuid));
          return uuid === descriptor.command ? command : event;
        } };
      } };
    },
    disconnect() { socket?.close(); this.connected = false; },
  };
  return { async requestDevice() { return device; } };
}

let client;
try {
  await until(async () => { try { return (await json('/health')).status === 'ok'; } catch { return false; } });
  for (const channel of ['simulation', 'ble']) {
    if (channel === 'ble') Object.defineProperty(globalThis, 'navigator', { configurable: true, value: { bluetooth: virtualBluetooth() } });
    client = new SerClient(url);
    client.requestPin = async () => (await json('/api/status')).pairing.pin;
    await client.connect(channel);
    assert.equal((await json('/api/status')).bluetooth, 'conectado');
    for (const address of [3, 8, 16, 32]) await json(`/api/simulation/modules/${address}`, { present: true });
    await json('/api/simulation/modules/3/values', { values: { temperature_c: 28.5 } });
    await json('/api/simulation/modules/8/values', { values: { infrared: [true] } });
    const png = Buffer.from('iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+jRZkAAAAASUVORK5CYII=', 'base64');
    const sha256 = createHash('sha256').update(png).digest('hex');
    const ready = await client.command('asset.begin', { name: 'test.png', sha256, size: png.length });
    if (!ready.complete) {
      await client.command('asset.chunk', { offset: 0, data: png.toString('base64') });
      await client.command('asset.commit', {});
    }
    assert.deepEqual((await client.command('asset.list', {})).assets.map(asset => ({ name: asset.name, kind: asset.kind })),
      [{ name: 'fase-tigrun-qubodup.wav', kind: 'audio' }, { name: 'menu-tiggo-qubodup.wav', kind: 'audio' }, { name: 'tema-titulo-beardalaxy.wav', kind: 'audio' }, { name: 'logo.png', kind: 'images' }, { name: 'logo_quadrada.png', kind: 'images' }, { name: 'test.png', kind: 'images' }]);
    const projectId = randomUUID();
    const project = Buffer.from(JSON.stringify({ schemaVersion: 1, id: projectId, name: 'Teste SER',
      createdAt: new Date().toISOString(), updatedAt: new Date().toISOString(), workspace: {},
      generatedPython: '', assets: [] }));
    await client.command('project.begin', { id: projectId, sha256: createHash('sha256').update(project).digest('hex'), size: project.length });
    assert.equal((await client.command('project.chunk', { offset: 0, data: project.toString('base64') })).offset, project.length);
    await client.command('project.commit', {});
    assert.equal((await client.command('project.list', {})).projects[0].id, projectId);
    assert.ok((await client.command('file.list', { directory: '' })).entries.some(entry => entry.name === 'programs'));
    assert.equal((await client.command('file.list', { directory: 'programs' })).entries[0].id, projectId);
    assert.deepEqual(Buffer.from((await client.command('project.read', { id: projectId, offset: 0 })).data, 'base64'), project);
    await client.command('project.delete', { id: projectId });
    assert.deepEqual((await client.command('project.list', {})).projects, []);
    const accepted = await client.command('program.upload', { version: 1,
      variables: ['temperature'], assets: [{ name: 'test.png', sha256 }], operations: [
        { operation: 'variable.set', name: 'temperature', value: { operation: 'module.read', address: 3, sensor: 'temperature_c' } },
        { operation: 'stepper.move', address: 16, value: 4 },
        { operation: 'servo.position', address: 32, value: 80 },
        { operation: 'display.show_image', file: 'test.png' },
        { operation: 'system.wait', seconds: .4 },
        { operation: 'audio.capture', seconds: .01 },
        { operation: 'system.wait', seconds: .4 },
        { operation: 'display.show_text', text: { operation: 'variable.get', name: 'temperature' } },
      ] });
    const completed = new Promise(resolve => { client.onExecution = resolve; });
    const started = await client.command('program.start', { program_id: accepted.program_id });
    assert.ok(started.execution_id);
    await until(async () => (await json('/api/display')).media?.kind === 'image');
    const image = await fetch(`${base}/api/assets/${sha256}/test.png`);
    assert.equal(image.headers.get('content-type'), 'image/png');
    assert.deepEqual(Buffer.from(await image.arrayBuffer()), png);
    await until(async () => (await fetch(base + '/api/recording')).ok);
    const recording = await fetch(base + '/api/recording');
    assert.equal(recording.headers.get('content-type'), 'audio/wav');
    assert.equal(Buffer.from(await recording.arrayBuffer()).subarray(0, 4).toString(), 'RIFF');
    const terminal = await Promise.race([completed, pause(5000).then(() => { throw Error('Sem evento terminal'); })]);
    assert.equal(terminal.type, 'execution.completed');
    assert.equal(terminal.execution_id, started.execution_id);
    assert.equal((await json('/api/display')).text, '28.5');
    assert.equal((await json('/api/modules/32/readings')).servo_degrees, 80);
    assert.equal((await json('/api/modules/16/readings')).stepper_energized, false);
    assert.equal((await fetch(base + '/api/recording')).status, 404);
    const dataProgram = await client.command('program.upload', { version: 1, operations: [
      { operation: 'control.wait_until', condition: { operation: 'operator', function: 'EQ', values: [
        { operation: 'data.read', channel: 'entrada', default: null }, 42] } },
      { operation: 'data.publish', channel: 'saida', value: { operation: 'data.read', channel: 'entrada', default: 0 } },
      { operation: 'system.wait', seconds: .1 },
    ] });
    const dataEvent = new Promise(resolve => { client.onData = resolve; });
    const dataCompleted = new Promise(resolve => { client.onExecution = resolve; });
    const dataStarted = await client.command('program.start', { program_id: dataProgram.program_id });
    await assert.rejects(client.sendInput(dataStarted.execution_id + 1, 'entrada', 42), /identificador/);
    await client.sendInput(dataStarted.execution_id, 'entrada', 42);
    const received = await Promise.race([dataEvent, pause(5000).then(() => { throw Error('Sem dados bidirecionais'); })]);
    assert.equal(received.execution_id, dataStarted.execution_id);
    assert.equal(received.channel, 'saida');
    assert.equal(received.value_type, 'number');
    assert.equal(received.value, 42);
    assert.equal(received.sequence, 1);
    await dataCompleted;
    assert.ok((await client.command('asset.list', {})).assets.some(asset => asset.name === 'test.png'));
    assert.deepEqual((await client.command('asset.delete', { name: 'test.png' })).assets.map(asset => asset.name), ['fase-tigrun-qubodup.wav', 'menu-tiggo-qubodup.wav', 'tema-titulo-beardalaxy.wav', 'logo.png', 'logo_quadrada.png']);
    await assert.rejects(client.sendInput(dataStarted.execution_id, 'entrada', 43), /ativa/);
    // O gerenciamento do SER encerra a conexão observada pelo cliente.
    const disconnected = new Promise(resolve => { client.onDisconnect = resolve; });
    await json('/api/connectivity', { action: 'bluetooth.disconnect' });
    await Promise.race([disconnected, pause(3000).then(() => { throw Error('Cliente não recebeu desconexão'); })]);
    client = null;
    await until(async () => (await json('/api/status')).bluetooth === 'desconectado');
    console.log(`SPW → ${channel === 'ble' ? 'API Web Bluetooth com rádio virtual' : 'simulação GATT'} → SER → módulos/PNG/WAV: OK`);
  }
} catch (error) {
  console.error(logs);
  throw error;
} finally {
  client?.disconnect();
  server.kill('SIGTERM');
  await new Promise(resolve => { if (server.exitCode !== null) resolve(); else server.once('exit', resolve); });
  await rm(temporary, { recursive: true, force: true });
}
