// SPDX-License-Identifier: MIT
pragma solidity ^0.8.24;

interface ISponsorRegistry {
    function lock() external payable;
    function lockFor(address payer) external payable;
    function setMaxGasPrice(uint256 maxGasPrice) external;
    function withdraw(uint256 amount) external;
    function claim() external;
    function lockedBalanceOf(address payer) external view returns (uint256);
    function maxGasPriceOf(address payer) external view returns (uint256);
    function withdrawalOf(address payer) external view returns (uint256 amount, uint64 unlockTime);
    function cfg() external view returns (address);
    function paused() external view returns (bool);
}
