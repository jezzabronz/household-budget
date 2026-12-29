// Wait until the app answers, however slow the machine is.
module.exports = async port => {
  for (let i = 0; i < 300; i++) {
    try { if ((await fetch(`http://127.0.0.1:${port}/health`)).ok) return; } catch (e) {}
    await new Promise(r => setTimeout(r, 100));
  }
  throw Error(`Nothing answered on port ${port} within 30 seconds`);
};
