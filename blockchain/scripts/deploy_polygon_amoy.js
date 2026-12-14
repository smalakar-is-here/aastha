const fs = require("fs");
const path = require("path");
const hre = require("hardhat");

async function main() {
  const [deployer] = await hre.ethers.getSigners();
  const network = await hre.ethers.provider.getNetwork();

  const adminAddress = process.env.AASTHA_ADMIN_ADDRESS || deployer.address;
  const oracleAddress = process.env.AASTHA_AI_ORACLE_ADDRESS || deployer.address;
  const moderatorAddress = process.env.AASTHA_MODERATOR_ADDRESS || deployer.address;

  console.log("==============================================================");
  console.log("Project AASTHA — Deploying AasthaMilestoneEscrow");
  console.log(`Network   : ${hre.network.name} (chainId=${network.chainId.toString()})`);
  console.log(`Deployer  : ${deployer.address}`);
  console.log(`Admin     : ${adminAddress}`);
  console.log(`AI Oracle : ${oracleAddress}`);
  console.log(`Moderator : ${moderatorAddress}`);
  console.log("==============================================================");

  const Factory = await hre.ethers.getContractFactory("AasthaMilestoneEscrow");
  const contract = await Factory.deploy(adminAddress, oracleAddress, moderatorAddress);
  await contract.waitForDeployment();

  const contractAddress = await contract.getAddress();
  const tx = contract.deploymentTransaction();

  console.log(`AasthaMilestoneEscrow deployed at: ${contractAddress}`);
  if (tx) {
    console.log(`Deployment tx hash              : ${tx.hash}`);
  }

  const outDir = path.join(__dirname, "..", "deployments");
  fs.mkdirSync(outDir, { recursive: true });
  const manifestPath = path.join(outDir, `${hre.network.name}.json`);
  const manifest = {
    contract: "AasthaMilestoneEscrow",
    version: "0.2.0",
    network: hre.network.name,
    chainId: Number(network.chainId),
    address: contractAddress,
    deployer: deployer.address,
    roles: {
      admin: adminAddress,
      aiOracle: oracleAddress,
      moderator: moderatorAddress,
    },
    txHash: tx ? tx.hash : null,
    deployedAt: new Date().toISOString(),
  };
  fs.writeFileSync(manifestPath, JSON.stringify(manifest, null, 2));
  console.log(`Saved deployment manifest to    : ${manifestPath}`);

  if (hre.network.name === "polygonAmoy") {
    console.log(
      `\nVerify on Polygonscan Amoy:\n  npx hardhat verify --network polygonAmoy ${contractAddress} ${adminAddress} ${oracleAddress} ${moderatorAddress}`
    );
  }
}

main().catch((err) => {
  console.error(err);
  process.exitCode = 1;
});
