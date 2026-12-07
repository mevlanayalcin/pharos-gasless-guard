// SPDX-License-Identifier: MIT
pragma solidity ^0.8.24;

/// @title ReferenceCounter
/// @notice Minimal reference target for sponsored-transaction verification:
///         positive inputs succeed, zero triggers an application-level revert.
contract ReferenceCounter {
    mapping(address => uint256) public countOf;
    uint256 public totalCount;
    uint256 public forbiddenCount;

    error ZeroValueNotAllowed();

    event Executed(address indexed caller, uint256 indexed input, uint256 senderCount, uint256 totalCount);
    event ForbiddenExecuted(address indexed caller, uint256 input);

    function execute(uint256 n) external returns (uint256) {
        if (n == 0) {
            revert ZeroValueNotAllowed();
        }
        uint256 next = countOf[msg.sender] + 1;
        countOf[msg.sender] = next;
        totalCount += 1;
        emit Executed(msg.sender, n, next, totalCount);
        return next;
    }

    function forbiddenAction(uint256 n) external returns (uint256) {
        forbiddenCount += n + 1;
        emit ForbiddenExecuted(msg.sender, n);
        return forbiddenCount;
    }
}
