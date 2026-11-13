.text
.balign 16
.globl ifmv
ifmv:
	sd fp, -16(sp)
	sd ra, -8(sp)
	add fp, sp, -16
	add sp, sp, -16
	bnez a0, .L2
	subw a0, a1, a2
	j .L3
.L2:
	addw a0, a1, a2
.L3:
	add sp, fp, 16
	ld ra, 8(fp)
	ld fp, 0(fp)
	ret
.type ifmv, @function
.size ifmv, .-ifmv
/* end function ifmv */

.text
.balign 16
.globl hoist1
hoist1:
	sd fp, -16(sp)
	sd ra, -8(sp)
	add fp, sp, -16
	add sp, sp, -16
	li t0, 0
.L5:
	li t1, 1
	subw a0, a0, t1
	addw t0, t0, 1
	bnez a0, .L5
	addw t1, a1, a2
	addw a0, t1, t0
	add sp, fp, 16
	ld ra, 8(fp)
	ld fp, 0(fp)
	ret
.type hoist1, @function
.size hoist1, .-hoist1
/* end function hoist1 */

.text
.balign 16
.globl hoist2
hoist2:
	sd fp, -16(sp)
	sd ra, -8(sp)
	add fp, sp, -16
	add sp, sp, -16
	addw t1, a1, a2
	li t0, 0
.L9:
	li t2, 1
	subw a0, a0, t2
	addw t0, t0, t1
	bnez a0, .L9
	addw a0, t1, t0
	add sp, fp, 16
	ld ra, 8(fp)
	ld fp, 0(fp)
	ret
.type hoist2, @function
.size hoist2, .-hoist2
/* end function hoist2 */

.section .note.GNU-stack,"",@progbits
