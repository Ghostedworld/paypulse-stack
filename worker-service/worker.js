const fs = require('fs');
const path = require('path');
const { createClient } = require('redis');

const REDIS_URL = process.env.REDIS_URL || 'redis://localhost:6379';
const RECEIPT_DIR = process.env.RECEIPT_DIR || '/data/receipts';
const WORKER_ID = process.env.WORKER_ID || 'worker-default';

fs.mkdirSync(RECEIPT_DIR, { recursive: true });

async function start() {
  const client = createClient({ url: REDIS_URL });
  client.on('error', (err) => console.error(`[${WORKER_ID}] Redis Error:`, err));
  await client.connect();
  console.log(`[${WORKER_ID}] Connected to Redis. Waiting for transactions...`);

  while (true) {
    // Blocking pop from queue
    const item = await client.brPop('tx_queue', 0);
    const tx = JSON.parse(item.element);
    const receiptFile = path.join(RECEIPT_DIR, `receipt_${tx.tx_id}.txt`);
    const content = `PROCESSED BY: ${WORKER_ID}\nTX_ID: ${tx.tx_id}\nUSER: ${tx.user_id}\nAMOUNT: ${tx.amount}\nDATE: ${new Date().toISOString()}\n`;
    
    fs.writeFileSync(receiptFile, content);
    console.log(`[${WORKER_ID}] Generated ${receiptFile}`);
  }
}

start();
