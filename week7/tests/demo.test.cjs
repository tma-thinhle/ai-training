const test = require('node:test');
const assert = require('node:assert/strict');
const demo = require('../web/demo.js');
const id = '11111111-1111-4111-8111-111111111111';

test('foreign record IDs cannot inject a different API path', async () => {
    let called = false;
    await assert.rejects(demo.negativeProbe(() => { called = true; }, 'foreign-report', '../me', 'author', 'ALPHA'));
    assert.equal(called, false);
});
test('cross-project probe uses normal read and expects backend denial', async () => {
    await demo.negativeProbe(async (...args) => {
        assert.deepEqual(args, ['reports/' + id, 'GET', undefined, [403,404]]);
    }, 'foreign-report', id, 'outsider', 'BETA');
});
test('send probe blocks approved reports and submits the exact draft revision', async () => {
    const calls = [];
    let state = 'approved';
    const request = async (...args) => {
        calls.push(args);
        return {status:200, data:{state, revision:4, creator:'author'}};
    };
    await assert.rejects(demo.negativeProbe(request, 'unapproved-send', id, 'reviewer', 'ALPHA'));
    assert.equal(calls.length, 1);
    state = 'draft'; calls.length = 0;
    await demo.negativeProbe(request, 'unapproved-send', id, 'reviewer', 'ALPHA');
    assert.deepEqual(calls[1], ['reports/' + id + '/send', 'POST', {expected_revision:4}, [403,409]]);
});
test('self approval requires the current author and submitted state', async () => {
    let calls = 0;
    const request = async () => { calls++; return {status:200, data:{creator:'other', state:'awaiting_review', revision:1}}; };
    await assert.rejects(demo.negativeProbe(request, 'self-approval', id, 'author', 'ALPHA'));
    assert.equal(calls, 1);
});
test('validation probes send invalid input and override only the probe token', async () => {
    const calls = [];
    const request = async (...args) => calls.push(args);
    await demo.negativeProbe(request, 'invalid-input', '', 'author', 'ALPHA');
    await demo.negativeProbe(request, 'invalid-token', '', 'author', 'ALPHA');
    assert.equal(calls[0][2].sprint_id, 0);
    assert.deepEqual(calls[1][4], {Authorization:'Bearer week7-invalid-demo-token'});
});
test('export summaries exclude credentials, report payloads and arbitrary usage fields', () => {
    assert.deepEqual(demo.summary({state:'draft', access_token:'secret', evidence:{body:'private'}}), {state:'draft'});
    const run = demo.telemetry({duration_ms:20, prompt:'private', steps:[{name:'draft', body:'private', usage:{actual_input:42, key:'secret'}}]});
    assert.deepEqual(run.steps, [{name:'draft', usage:{actual_input:42}}]);
});
