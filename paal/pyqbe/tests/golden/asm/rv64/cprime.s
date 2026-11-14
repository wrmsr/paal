.text
.balign 16
.globl main
main:
	sd fp, -16(sp)
	sd ra, -8(sp)
	add fp, sp, -16
	add sp, sp, -16
	li t3, 5
	li t4, 11
	li t0, 12
.L1:
	xor t1, t3, 201
	snez t1, t1
	beqz t1, .L15
	li t1, 2
	remw t1, t0, t1
	xor t1, t1, 0
	seqz t1, t1
	li t2, 1
	beqz t1, .L4
	li t2, 0
.L4:
	li t1, 3
.L5:
	slt t5, t1, t0
	beqz t5, .L9
	remw t5, t0, t1
	xor t5, t5, 0
	seqz t5, t5
	bnez t5, .L8
	addw t1, t1, 2
	j .L5
.L8:
	li t2, 0
.L9:
	bnez t2, .L11
	mv t1, t0
	mv t0, t4
	j .L13
.L11:
	addw t3, t3, 1
	mv t1, t0
.L13:
	addw t1, t1, 1
	mv t4, t0
	mv t0, t1
	j .L1
.L15:
	xor t0, t4, 1229
	snez t0, t0
	bnez t0, .L17
	li a0, 0
	j .L18
.L17:
	li a0, 1
.L18:
	add sp, fp, 16
	ld ra, 8(fp)
	ld fp, 0(fp)
	ret
.type main, @function
.size main, .-main
/* end function main */

.section .note.GNU-stack,"",@progbits
